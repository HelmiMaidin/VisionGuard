"""Durable per-incident/per-device FCM delivery, outside the camera thread.

FCM acceptance is not a receipt that a person saw/heard a notification. Ambiguous
network retries can repeat transport delivery; stable notification tags and client
incident deduplication keep one logical notification. No tokens/SDK errors logged.
"""
from contextlib import closing
from datetime import datetime, timedelta
import logging
import os
from pathlib import Path
import sqlite3
from threading import Event, Thread
from time import time

from alert_config import INCIDENT_WINDOW_SECONDS
from incident_manager import behaviour_names
from mobile_pairing import PairingError

LOGGER = logging.getLogger(__name__)
RETRY_DELAYS = (30, 120)


class PushStore:
    def __init__(self, database, pairing):
        self.database, self.pairing = database, pairing

    def initialize(self):
        """Additive transaction only. Back up before first real execution."""
        with closing(self.database._connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            first_setup=connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='push_deliveries'").fetchone() is None
            fields = {r['name'] for r in connection.execute('PRAGMA table_info(paired_devices)')}
            for name, sql in dict(push_token='TEXT', push_platform='TEXT', push_token_updated_at='REAL',
                                  push_enabled='INTEGER NOT NULL DEFAULT 0',
                                  push_sound='INTEGER NOT NULL DEFAULT 1',
                                  push_vibration='INTEGER NOT NULL DEFAULT 1').items():
                if name not in fields:
                    connection.execute(f'ALTER TABLE paired_devices ADD COLUMN {name} {sql}')
            connection.execute('''CREATE TABLE IF NOT EXISTS push_deliveries (
                incident_id INTEGER NOT NULL REFERENCES behaviour_events(id) ON DELETE CASCADE,
                device_id TEXT NOT NULL REFERENCES paired_devices(device_id) ON DELETE CASCADE,
                status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                next_attempt REAL NOT NULL DEFAULT 0, receipt TEXT, error TEXT,
                PRIMARY KEY(incident_id,device_id))''')
            connection.execute('CREATE INDEX IF NOT EXISTS idx_push_due ON push_deliveries(status,next_attempt)')
            if first_setup:
                connection.execute("UPDATE behaviour_events SET notification_status='skipped',notification_error=? "
                    "WHERE notification_status='pending'",('Historical delivery state; not replayed by FCM.',))

    def update(self, device, data):
        keys = {'push_token','platform','enabled','sound','vibration'}
        if not isinstance(data,dict) or set(data) != keys:
            raise PairingError('invalid_request','Send token, platform and all notification preferences.')
        token = data['push_token']
        if (token is not None and (not isinstance(token,str) or not 20 <= len(token) <= 4096
                                   or any(c.isspace() or ord(c) < 33 for c in token))):
            raise PairingError('invalid_request','Invalid notification registration.')
        if data['platform'] != device['platform'] or any(type(data[k]) is not bool for k in ('enabled','sound','vibration')):
            raise PairingError('invalid_request','Invalid notification preferences.')
        if data['enabled'] and token is None:
            raise PairingError('invalid_request','A valid push token is required to enable delivery.')
        with self.pairing.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            if token:
                # A refreshed/re-paired installation must not be targeted twice.
                connection.execute('UPDATE paired_devices SET push_token=NULL,push_enabled=0 '
                                   'WHERE push_token=? AND device_id!=?',(token,device['device_id']))
            result = connection.execute('''UPDATE paired_devices SET push_token=?,push_platform=?,
                push_token_updated_at=?,push_enabled=?,push_sound=?,push_vibration=?
                WHERE device_id=? AND active=1''',
                (token,data['platform'],time(),int(data['enabled']),int(data['sound']),
                 int(data['vibration']),device['device_id']))
            if not result.rowcount:
                raise PairingError('unauthorized','This device registration was revoked.',401)
        return dict(enabled=data['enabled'], sound=data['sound'], vibration=data['vibration'],
                    token_registered=bool(token))

    def enqueue(self, connection, incident_id, ready):
        # Called ONLY on first master insertion, inside its existing transaction.
        # Reads, ordinary detections, merges and reconnection never enqueue.
        due = self.database.local_time((datetime.now(self.database.timezone) +
                                        timedelta(seconds=INCIDENT_WINDOW_SECONDS)).isoformat())
        connection.execute('''UPDATE behaviour_events SET notification_status=?,notification_due_at=?,
            notification_error=? WHERE id=? AND notification_status='not_sent' ''',
            ('pending' if ready else 'failed', due if ready else None,
             None if ready else 'Firebase is not configured; no retrospective delivery.',incident_id))


class DeliveryError(Exception):
    def __init__(self, kind='transient'):
        self.kind=kind


class FcmSender:
    def __init__(self):
        self.app=None
        self.ready=False

    def prepare(self):
        path=os.environ.get('VISIONGUARD_FIREBASE_CREDENTIALS') or os.environ.get('GOOGLE_APPLICATION_CREDENTIALS')
        if not path:
            return False
        try:
            import firebase_admin
            from firebase_admin import credentials
            self.app=firebase_admin.initialize_app(credentials.Certificate(str(Path(path).expanduser())),
                options={'httpTimeout':10},name='visionguard-push')
            self.ready=True
        except Exception:
            LOGGER.warning('Push configuration unavailable. Surveillance remains operational.')
        return self.ready

    def send(self, incident, device, system, test=False):
        from firebase_admin import messaging, exceptions
        title='VisionGuard Test Notification' if test else 'VisionGuard Alert'
        moment=datetime.fromisoformat(incident['timestamp'])
        clock=moment.strftime('%I:%M %p').lstrip('0')
        body=('Safe delivery check - no surveillance event created.' if test else
              ' / '.join(behaviour_names(incident['event_type']))+' detected\n'+incident['camera_source']+' / '+clock+' MYT')
        sound=bool(device['push_sound'])
        vibration=bool(device['push_vibration'])
        channel=f'visionguard_alerts_s{int(sound)}v{int(vibration)}'
        data={'kind':'test' if test else 'incident','system_id':system['system_id']}
        if not test:
            data['incident_id']=str(incident['id'])
        message=messaging.Message(token=device['push_token'],notification=messaging.Notification(title=title,body=body),
            data=data,android=messaging.AndroidConfig(priority='high',ttl=timedelta(minutes=5),
                collapse_key='visionguard-'+str(incident['id']),
                notification=messaging.AndroidNotification(channel_id=channel,tag='visionguard-'+str(incident['id']),
                    sound='default' if sound else None,default_sound=sound,default_vibrate_timings=vibration)),
            apns=messaging.APNSConfig(headers={'apns-priority':'10','apns-collapse-id':'visionguard-'+str(incident['id'])},
                payload=messaging.APNSPayload(aps=messaging.Aps(sound='default' if sound else None))))
        try:
            return messaging.send(message,app=self.app)
        except (messaging.UnregisteredError, messaging.SenderIdMismatchError):
            raise DeliveryError('invalid_token') from None
        except (exceptions.UnavailableError,exceptions.DeadlineExceededError,exceptions.ResourceExhaustedError):
            raise DeliveryError('transient') from None
        except Exception:
            raise DeliveryError('permanent') from None


class PushService:
    def __init__(self, store, sender=None):
        self.store=store
        self.sender=sender or FcmSender()
        self.stop_event=Event()
        self.thread=None

    def start(self):
        ready=self.sender.prepare()
        self.store.database.push_enqueue=lambda connection,identity: self.store.enqueue(connection,identity,ready)
        if ready:
            self.thread=Thread(target=self._run,name='VisionGuardPush',daemon=True)
            self.thread.start()
        LOGGER.info('Push service: %s','ready' if ready else 'not configured (camera unaffected)')

    def close(self):
        self.stop_event.set()
        if self.thread: self.thread.join(timeout=2)

    def _run(self):
        while not self.stop_event.wait(1):
            try: self.tick()
            except Exception: LOGGER.warning('Push worker retry deferred; surveillance continues.')

    def tick(self, now=None):
        now=time() if now is None else now
        db=self.store.database
        local=datetime.fromtimestamp(now,db.timezone).isoformat(timespec='seconds')
        with closing(db._connect()) as connection,connection:
            rows=[dict(r) for r in connection.execute("SELECT * FROM behaviour_events WHERE notification_status='pending' "
                  'AND notification_due_at<=? ORDER BY id LIMIT 10',(local,))]
        for incident in rows:
            with closing(db._connect()) as connection,connection:
                connection.execute('BEGIN IMMEDIATE')
                # Snapshot recipient set once; successful devices are never resent.
                if incident['notification_attempts']==0:
                    connection.execute('''INSERT OR IGNORE INTO push_deliveries(incident_id,device_id,status)
                        SELECT ?,device_id,'pending' FROM paired_devices
                        WHERE active=1 AND push_enabled=1 AND push_token IS NOT NULL''',(incident['id'],))
                jobs=[dict(r) for r in connection.execute('''SELECT p.*,d.* FROM push_deliveries p
                    JOIN paired_devices d ON d.device_id=p.device_id
                    WHERE p.incident_id=? AND p.status='pending' AND p.next_attempt<=?''',(incident['id'],now))]
            LOGGER.info('Push incident %s: %s due targets',incident['id'],len(jobs))
            for job in jobs:
                if self.stop_event.is_set(): return
                # Recheck active subscription immediately before each network send.
                with closing(db._connect()) as connection:
                    current=connection.execute('''SELECT * FROM paired_devices WHERE device_id=?
                        AND active=1 AND push_enabled=1 AND push_token IS NOT NULL''',(job['device_id'],)).fetchone()
                    exists=connection.execute('SELECT 1 FROM behaviour_events WHERE id=?',(incident['id'],)).fetchone()
                if not exists: break
                status,error,receipt,next_at='skipped',None,None,0
                attempts=job['attempts']
                token=None
                if current is not None:
                    current=dict(current)
                    token=current['push_token']
                    attempts+=1
                    try:
                        with self.store.pairing.connection() as connection:
                            system=self.store.pairing.identity(connection)
                        receipt=self.sender.send(incident,current,system)
                        status='sent'
                    except DeliveryError as failure:
                        error=failure.kind  # Never record the raw SDK error/token.
                        status='pending' if failure.kind=='transient' and attempts<3 else 'failed'
                        if status=='pending': next_at=now+RETRY_DELAYS[attempts-1]
                    except Exception:
                        error,status='delivery_error','failed'
                with closing(db._connect()) as connection,connection:
                    connection.execute('''UPDATE push_deliveries SET status=?,attempts=?,next_attempt=?,receipt=?,error=?
                        WHERE incident_id=? AND device_id=?''',(status,attempts,next_at,receipt,error,incident['id'],job['device_id']))
                    if error=='invalid_token':
                        connection.execute('UPDATE paired_devices SET push_token=NULL,push_enabled=0 '
                            'WHERE device_id=? AND push_token=?',(job['device_id'],token))
                LOGGER.info('Push incident %s delivery: %s',incident['id'],status)
            with closing(db._connect()) as connection,connection:
                states=list(connection.execute('SELECT status,attempts FROM push_deliveries WHERE incident_id=?',(incident['id'],)))
                status=('skipped' if not states else 'pending' if any(r['status']=='pending' for r in states)
                        else 'failed' if any(r['status']=='failed' for r in states) else 'sent' if any(r['status']=='sent' for r in states) else 'skipped')
                connection.execute('''UPDATE behaviour_events SET notification_status=?,notification_attempts=?,
                    notification_sent_at=?,notification_error=? WHERE id=?''',
                    (status,max([r['attempts'] for r in states] or [1]),local if status=='sent' else None,
                     'Some deliveries failed' if status=='failed' else None,incident['id']))

    def test_notification(self):
        """Run only from the explicit local CLI, never a remotely exposed route."""
        if not self.sender.prepare(): raise RuntimeError('Firebase configuration is not ready.')
        with self.store.pairing.connection() as connection:
            devices=[dict(r) for r in connection.execute('SELECT * FROM paired_devices '
                     'WHERE active=1 AND push_enabled=1 AND push_token IS NOT NULL')]
            system=self.store.pairing.identity(connection)
        event=dict(id='test',timestamp=self.store.database.local_time(),event_type='',camera_source='')
        sent=0
        for device in devices:
            try:
                self.sender.send(event,device,system,test=True)
                sent+=1
            except Exception: LOGGER.warning('Test push failed for a subscribed device (details redacted).')
        return dict(targets=len(devices),accepted=sent)
