"""FCM delivery protocol tested with fake sender and temporary database only."""
from contextlib import closing
from time import time
import unittest
from unittest.mock import patch

from flask import Flask
import test_mobile_incidents as baseline
from mobile_api import register_mobile_api
from push_notification_service import PushStore,PushService,DeliveryError,FcmSender


class FakeSender:
    def __init__(self): self.calls=[]; self.failure=None
    def prepare(self): return True
    def send(self,incident,device,system,test=False):
        self.calls.append((incident['id'],device['device_id'],incident['event_type']))
        if self.failure: raise DeliveryError(self.failure)
        return 'test-receipt'


class PushTests(unittest.TestCase):
    event=baseline.MobileIncidentTests.event
    get=baseline.MobileIncidentTests.get

    def setUp(self):
        baseline.MobileIncidentTests.setUp(self)
        self.push=PushStore(self.db,self.store)
        self.push.initialize()
        self.sender=FakeSender()
        self.service=PushService(self.push,self.sender)
        self.db.push_enqueue=lambda c,i:self.push.enqueue(c,i,True)
        self.app=Flask(__name__)
        register_mobile_api(self.app,self.store,self.adapter,self.push)
        self.client=self.app.test_client()
        self.body=dict(push_token='synthetic-token-never-used-with-fcm',platform='android',enabled=True,sound=True,vibration=True)

    def register(self,body=None,headers=None):
        return self.client.post('/api/mobile/push-token',json=body or self.body,
            headers=self.headers if headers is None else headers,environ_overrides={'REMOTE_ADDR':'192.168.1.20'})

    def row(self): return self.db.get_all_events()[0]

    def test_push_token_auth_bound_to_device_and_not_exposed(self):
        self.assertEqual(self.register(headers={}).status_code,401)
        response=self.register()
        self.assertEqual(response.status_code,200)
        self.assertNotIn(self.body['push_token'],response.get_data(as_text=True))
        self.assertNotIn(self.body['push_token'],str(self.store.overview()))
        self.assertEqual(self.register(dict(self.body,device_id='arbitrary')).status_code,400)
        self.assertEqual(self.register(dict(self.body,platform='ios')).status_code,400)
        self.store.revoke(self.registration['device']['device_id'])
        self.assertEqual(self.register().status_code,401)

    def test_refresh_updates_existing_device_and_preferences(self):
        self.register()
        self.register(dict(self.body,push_token='new-synthetic-registration-token',sound=False,vibration=False))
        with self.store.connection() as c:
            row=c.execute('SELECT * FROM paired_devices').fetchone()
            self.assertEqual(row['push_token'],'new-synthetic-registration-token')
            self.assertEqual(row['push_sound'],0)
            self.assertEqual(row['push_vibration'],0)
        self.assertEqual(self.store.overview()['connected_devices'],1)

    def test_schema_is_additive_and_historical_pending_is_not_replayed(self):
        before=self.store.overview()['system']
        self.push.initialize()
        self.assertEqual(before,self.store.overview()['system'])
        self.assertEqual(self.store.authenticate(self.registration['device_credential'])['device']['active'],True)
        self.assertFalse(self.db.get_all_events())

    def test_combined_incident_waits_window_and_sends_once(self):
        self.register()
        row,event=self.event()
        first=row['notification_due_at']
        self.service.tick(now=time())
        self.assertEqual(self.sender.calls,[])
        event['behaviours']=['Intrusion','Loitering','Unusual Movement']
        self.db.save_behaviour_event(event,.95)
        self.assertEqual(self.row()['notification_due_at'],first)
        self.service.tick(now=time()+11)
        self.service.tick(now=time()+12)
        self.assertEqual(len(self.sender.calls),1)
        self.assertEqual(self.sender.calls[0][2],'Intrusion, Loitering, Unusual Movement')
        self.assertEqual(self.row()['notification_status'],'sent')

    def test_disabled_and_revoked_devices_are_skipped(self):
        self.register(dict(self.body,enabled=False))
        self.event()
        self.service.tick(now=time()+11)
        self.assertFalse(self.sender.calls)
        self.register()
        self.event(track=8)
        self.store.revoke(self.registration['device']['device_id'])
        self.service.tick(now=time()+11)
        self.assertFalse(self.sender.calls)

    def test_retry_is_bounded_and_successful_devices_not_resent(self):
        self.register()
        self.event()
        self.sender.failure='transient'
        now=time()+11
        self.service.tick(now=now)
        self.assertEqual(len(self.sender.calls),1)
        self.service.tick(now=now+1)
        self.assertEqual(len(self.sender.calls),1)
        self.service.tick(now=now+31)
        self.service.tick(now=now+152)
        self.service.tick(now=now+10000)
        self.assertEqual(len(self.sender.calls),3)
        self.assertEqual(self.row()['notification_status'],'failed')
        self.assertEqual(self.row()['notification_attempts'],3)

    def test_invalid_token_does_not_revoke_pairing(self):
        self.register()
        self.event()
        self.sender.failure='invalid_token'
        self.service.tick(now=time()+11)
        with self.store.connection() as c:
            device=c.execute('SELECT * FROM paired_devices').fetchone()
        self.assertIsNone(device['push_token'])
        self.assertEqual(device['active'],1)
        self.assertEqual(self.row()['notification_status'],'failed')

    def test_partial_failure_retries_only_unsent_phone(self):
        self.register()
        second=self.store.pair(dict(pairing_code=self.store.generate()['pairing_code'],device_name='Second phone',platform='ios'))
        self.push.update(second['device'],dict(self.body,platform='ios',push_token='second-synthetic-registration-token'))
        original=self.sender.send
        failed_once=set()
        def send(incident,device,system,test=False):
            result=original(incident,device,system,test)
            if device['device_id']==second['device']['device_id'] and not failed_once:
                failed_once.add(device['device_id'])
                raise DeliveryError('transient')
            return result
        self.sender.send=send
        self.event()
        now=time()+11
        self.service.tick(now=now)
        self.service.tick(now=now+31)
        self.assertEqual(len(self.sender.calls),3)
        self.assertEqual(sum(c[1]==self.registration['device']['device_id'] for c in self.sender.calls),1)
        self.assertEqual(self.row()['notification_status'],'sent')

    def test_multiple_phones_each_receive_one_and_no_ordinary_detection_push(self):
        self.register()
        second=self.store.pair(dict(pairing_code=self.store.generate()['pairing_code'],device_name='Second phone',platform='ios'))
        self.push.update(second['device'],dict(self.body,platform='ios',push_token='second-synthetic-registration-token'))
        self.db.save_detections([dict(tracking_id=1,object_class='person',confidence=.9,camera_source='Camera 1',session_id='test')])
        self.service.tick(now=time()+11)
        self.assertFalse(self.sender.calls)
        self.event()
        self.service.tick(now=time()+11)
        self.assertEqual(len(self.sender.calls),2)
        self.assertEqual(len({c[1] for c in self.sender.calls}),2)

    def test_deleted_master_cancels_delivery_and_no_retroactive_subscription(self):
        self.register()
        row,_=self.event()
        self.db.delete_event(row['id'])
        self.service.tick(now=time()+11)
        self.assertFalse(self.sender.calls)
        self.register(dict(self.body,enabled=False))
        self.event(track=8)
        self.service.tick(now=time()+11)
        self.register()
        self.service.tick(now=time()+12)
        self.assertFalse(self.sender.calls)

    def test_unconfigured_service_does_not_queue_historical_work(self):
        self.db.push_enqueue=lambda c,i:self.push.enqueue(c,i,False)
        self.event()
        self.assertEqual(self.row()['notification_status'],'failed')
        self.assertEqual(self.row()['notification_attempts'],0)
        self.service.tick(now=time()+11)
        self.assertFalse(self.sender.calls)

    def test_fcm_payload_is_minimal_with_sound_vibration_and_no_secrets(self):
        self.register()
        self.event()
        sender=FcmSender(); sender.app=object()
        with self.store.connection() as c:
            device=dict(c.execute('SELECT * FROM paired_devices').fetchone())
            system=self.store.identity(c)
        with patch('firebase_admin.messaging.send',return_value='receipt') as send:
            sender.send(self.row(),device,system)
        message=send.call_args.args[0]
        self.assertEqual(set(message.data),{'kind','system_id','incident_id'})
        self.assertEqual(message.notification.title,'VisionGuard Alert')
        self.assertEqual(message.android.notification.channel_id,'visionguard_alerts_s1v1')
        self.assertEqual(message.apns.payload.aps.sound,'default')
        self.assertNotIn('snapshot_path',message.data)

    def test_sound_off_selects_separate_silent_channel_for_each_vibration_mode(self):
        self.register(); self.event()
        sender = FcmSender(); sender.app = object()
        with self.store.connection() as connection:
            device = dict(connection.execute('SELECT * FROM paired_devices').fetchone())
            system = self.store.identity(connection)
        for vibration in (False, True):
            device.update(push_sound=0, push_vibration=int(vibration))
            with patch('firebase_admin.messaging.send', return_value='fixture') as send:
                sender.send(self.row(), device, system)
            notification = send.call_args.args[0].android.notification
            self.assertEqual(notification.channel_id, 'visionguard_alerts_s0v' + str(int(vibration)))
            self.assertFalse(notification.default_sound)
            self.assertIsNone(notification.sound)
            self.assertEqual(notification.default_vibrate_timings, vibration)

    def test_lan_test_and_admin_routes_stay_blocked(self):
        for path in ('/api/mobile/test-notification','/api/push/test','/api/settings','/api/mobile/devices'):
            self.assertEqual(self.get(path).status_code,403)


if __name__=='__main__': unittest.main()
