"""Dedicated authenticated settings routes; disposable SQLite, no camera/server."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest

from flask import Flask
import test_mobile_incidents as baseline
from mobile_api import register_mobile_api
from settings_store import SettingsStore, DEFAULT_SETTINGS


class MobileSettingsTests(unittest.TestCase):
    def setUp(self):
        baseline.MobileIncidentTests.setUp(self)
        self.settings=SettingsStore(self.db)
        self.app=Flask(__name__)
        register_mobile_api(self.app,self.store,self.adapter,settings=self.settings)
        self.app.add_url_rule('/api/settings',view_func=lambda: {'private':True},methods=['GET','PUT'])
        self.client=self.app.test_client()

    def request(self,method='GET',body=None,auth=True,path='/api/mobile/settings'):
        return self.client.open(path,method=method,json=body,
            headers=self.headers if auth else {},environ_overrides={'REMOTE_ADDR':'192.168.1.20'})

    def test_get_is_authenticated_and_never_exposes_credentials(self):
        self.assertEqual(self.request(auth=False).status_code,401)
        response=self.request()
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json['settings'],DEFAULT_SETTINGS)
        self.assertNotIn(self.registration['device_credential'],response.get_data(as_text=True))
        self.assertEqual(response.headers['Cache-Control'],'no-store')

    def test_missing_and_revoked_tokens_cannot_patch(self):
        self.assertEqual(self.request('PATCH',{'low_light_mode':'off'},False).status_code,401)
        self.store.revoke(self.registration['device']['device_id'])
        for method in ('GET','PATCH'):
            self.assertEqual(self.request(method,{'low_light_mode':'off'} if method=='PATCH' else None).status_code,401)
        self.assertEqual(self.settings.snapshot(),DEFAULT_SETTINGS)

    def test_partial_patch_preserves_other_values(self):
        response=self.request('PATCH',{'loitering_threshold':5})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json['settings'],{**DEFAULT_SETTINGS,'loitering_threshold':5})
        self.assertEqual(self.request().json['settings'],self.settings.snapshot())

    def test_supported_modes_and_numeric_bounds(self):
        for mode in ('auto','on','off'):
            self.assertEqual(self.request('PATCH',{'low_light_mode':mode}).status_code,200)
        for values in (dict(detection_confidence=.1,loitering_threshold=1,unusual_movement_threshold=1),
                       dict(detection_confidence=.95,loitering_threshold=3600,unusual_movement_threshold=10000)):
            self.assertEqual(self.request('PATCH',values).status_code,200)

    def test_unknown_keys_and_control_payloads_rejected(self):
        for key in ('camera_index','monitoring_enabled','zone','device_id','push_token','__class__','database_path'):
            with self.subTest(key=key):
                self.assertEqual(self.request('PATCH',{'low_light_mode':'off',key:1}).status_code,400)
        self.assertEqual(self.settings.snapshot(),DEFAULT_SETTINGS)

    def test_incorrect_types_and_nonfinite_values_rejected(self):
        for key in ('detection_confidence','loitering_threshold','unusual_movement_threshold'):
            for value in (True,None,'5',[],{},float('nan'),float('inf')):
                with self.subTest(key=key,value=value):
                    self.assertEqual(self.request('PATCH',{key:value}).status_code,400)
        for value in (None,True,2,'night','AUTO'):
            self.assertEqual(self.request('PATCH',{'low_light_mode':value}).status_code,400)

    def test_out_of_range_and_empty_payload_atomic(self):
        for payload in ({},[],{'detection_confidence':.099},{'detection_confidence':.951},
                        {'loitering_threshold':.99},{'loitering_threshold':3601},
                        {'unusual_movement_threshold':0},{'unusual_movement_threshold':10001},
                        {'low_light_mode':'off','loitering_threshold':0}):
            self.assertEqual(self.request('PATCH',payload).status_code,400)
        self.assertEqual(self.settings.snapshot(),DEFAULT_SETTINGS)

    def test_malformed_json_and_non_json_rejected(self):
        for data,content_type in (('{broken','application/json'),('x','text/plain')):
            self.assertEqual(self.client.patch('/api/mobile/settings',data=data,content_type=content_type,
                headers=self.headers,environ_overrides={'REMOTE_ADDR':'192.168.1.20'}).status_code,400)

    def test_web_and_all_other_controls_stay_laptop_only(self):
        for path in ('/api/settings','/settings','/api/camera/start','/api/monitoring/start','/api/events/delete-all','/api/mobile/devices'):
            self.assertEqual(self.request(path=path).status_code,403)
        self.assertEqual(self.request('POST',{'low_light_mode':'off'}).status_code,403)

    def test_persistence_and_shared_store_changes(self):
        self.request('PATCH',{'low_light_mode':'off'})
        restarted=SettingsStore(self.db)
        self.assertEqual(restarted.snapshot()['low_light_mode'],'off')
        self.settings.update({'detection_confidence':.7})
        self.assertEqual(self.request().json['settings']['detection_confidence'],.7)
        self.request('PATCH',{'loitering_threshold':8})
        self.assertEqual(self.settings.snapshot()['detection_confidence'],.7)

    def test_concurrent_disjoint_patches_preserve_all_fields(self):
        barrier=Barrier(3)
        def change(item):
            barrier.wait()
            self.settings.update(item)
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(change,[{'detection_confidence':.8},{'loitering_threshold':7},{'low_light_mode':'off'}]))
        self.assertEqual(self.settings.snapshot(),{**DEFAULT_SETTINGS,'detection_confidence':.8,'loitering_threshold':7,'low_light_mode':'off'})
        self.assertEqual(SettingsStore(self.db).snapshot(),self.settings.snapshot())

    def test_storage_failures_return_503_and_keep_snapshot(self):
        self.db.save_settings=lambda _:False
        self.assertEqual(self.request('PATCH',{'low_light_mode':'off'}).status_code,503)
        self.assertEqual(self.settings.snapshot(),DEFAULT_SETTINGS)
        self.db.load_settings=lambda _:None
        self.assertEqual(self.request().status_code,503)


if __name__=='__main__': unittest.main()
