"""Step 2 acceptance: isolated Flask + temporary SQLite/evidence; no app/camera."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import numpy as np
from flask import Flask

from database import Database
from mobile_api import register_mobile_api
from mobile_incidents import MobileIncidents
from mobile_pairing import PairingStore
from snapshot_store import SnapshotStore


class MobileIncidentTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.snapshots = SnapshotStore(self.root / 'static')
        self.db = Database(self.root / 'test.db', snapshots=self.snapshots)
        self.store = PairingStore(self.db.path, 'Test Laptop')
        self.store.initialize()
        self.registration = self.store.pair(dict(pairing_code=self.store.generate()['pairing_code'],
                                                device_name='Disposable Phone', platform='android'))
        self.headers = {'Authorization':'Bearer ' + self.registration['device_credential']}
        self.camera = dict(camera='waiting', source='Camera 1')
        self.monitoring = dict(monitoring_enabled=False, behaviour_monitoring='stopped')
        self.adapter = MobileIncidents(self.db, self.snapshots, lambda:dict(self.camera), lambda:dict(self.monitoring))
        self.app = Flask(__name__)
        register_mobile_api(self.app, self.store, self.adapter)
        self.app.add_url_rule('/api/status', view_func=lambda: {'private':True})
        self.client = self.app.test_client()

    def get(self, path, auth=True):
        return self.client.get(path, headers=self.headers if auth else {},
                               environ_overrides={'REMOTE_ADDR':'192.168.1.20'})

    def event(self, track=7, names=None, at=None, image=False):
        event = dict(event_id=str(uuid4()), person_id=track, session_id='test', camera='Camera 1',
                     timestamp=at or self.db.local_time(), event_type='Intrusion',
                     behaviours=names or ['Intrusion'])
        if image:
            event['snapshot_path'] = self.snapshots.capture(np.full((40,60,3),100,dtype=np.uint8), event)
        self.assertTrue(self.db.save_behaviour_event(event, .91))
        return self.db.get_all_events()[0], event

    def test_every_phone_route_authenticates_before_reading(self):
        paths = ['/api/mobile/status', '/api/mobile/incidents', '/api/mobile/incidents/1',
                 '/api/mobile/incidents/1/evidence']
        for path in paths:
            self.assertEqual(self.get(path, False).status_code, 401)
            for token in ('', 'Basic abc', 'Bearer x', 'Bearer ' + 'x'*43, 'Bearer ' + 'x'*43 + ' extra'):
                response = self.client.get(path, headers={'Authorization':token},
                                           environ_overrides={'REMOTE_ADDR':'192.168.1.20'})
                self.assertEqual(response.status_code, 401)
        self.assertEqual(self.client.post('/api/mobile/incidents/1/review', json={}).status_code, 401)

    def test_status_uses_independent_cached_camera_and_monitoring_state(self):
        response = self.get('/api/mobile/status')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['system'], {'name':'Test Laptop', 'online':True})
        self.assertFalse(response.json['camera']['active'])
        self.camera['camera'] = 'connected'
        self.assertTrue(self.get('/api/mobile/status').json['camera']['active'])
        self.assertFalse(self.get('/api/mobile/status').json['monitoring']['active'])
        self.monitoring.update(monitoring_enabled=True, behaviour_monitoring='waiting_for_tracking')
        self.assertTrue(self.get('/api/mobile/status').json['monitoring']['active'])
        self.assertEqual(response.json['incidents']['today'], 0)
        self.assertIsNone(response.json['latest_incident'])

    def test_combined_master_feed_includes_incidents_without_alerts(self):
        row, _ = self.event(names=['Intrusion','Loitering','Intrusion'])
        with closing(self.db._connect()) as connection, connection:
            connection.execute('DELETE FROM alerts')
        response = self.get('/api/mobile/incidents')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json['incidents']), 1)
        record = response.json['incidents'][0]
        self.assertEqual(record['behaviours'], ['Intrusion','Loitering'])
        self.assertEqual(record['id'], row['id'])
        self.assertEqual(record['track_id'], 7)
        self.assertNotIn('snapshot_path', record)
        self.assertNotIn('session_id', record)

    def test_pagination_is_bounded_and_validated(self):
        for track in range(3): self.event(track)
        page = self.get('/api/mobile/incidents?limit=2&offset=0').json
        self.assertEqual(len(page['incidents']), 2)
        self.assertTrue(page['has_more'])
        second = self.get('/api/mobile/incidents?limit=2&offset=2').json
        self.assertEqual(len(second['incidents']), 1)
        self.assertFalse(second['has_more'])
        self.assertFalse({r['id'] for r in page['incidents']} & {r['id'] for r in second['incidents']})
        for query in ('limit=101','limit=0','offset=-1','limit=oops','limit=1&limit=2','path=../secret','offset=99999999999'):
            self.assertEqual(self.get('/api/mobile/incidents?' + query).status_code, 400)

    def test_detail_and_missing_incident(self):
        row, _ = self.event(names=['Intrusion','Unusual Movement'])
        response = self.get(f'/api/mobile/incidents/{row["id"]}')
        self.assertEqual(response.json['incident']['behaviours'], ['Intrusion','Unusual Movement'])
        self.assertEqual(response.json['incident']['confidence'], .91)
        self.assertTrue(response.json['incident']['timestamp'].endswith('+08:00'))
        self.assertNotIn('last_updated', response.json['incident'])
        self.assertEqual(self.get('/api/mobile/incidents/999999').status_code, 404)

    def test_evidence_requires_auth_ownership_and_private_response(self):
        row, _ = self.event(image=True)
        url = f'/api/mobile/incidents/{row["id"]}/evidence'
        self.assertEqual(self.get(url, False).status_code, 401)
        response = self.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, 'image/jpeg')
        self.assertTrue(response.data.startswith(b'\xff\xd8'))
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
        response.close()
        self.assertEqual(self.get('/api/mobile/incidents').json['incidents'][0]['has_evidence'], True)
        self.assertNotIn('event_snapshots', self.get(f'/api/mobile/incidents/{row["id"]}').get_data(as_text=True))
        self.snapshots.resolve(row['snapshot_path']).unlink()
        self.assertEqual(self.get(url).status_code, 404)

    def test_evidence_rejects_traversal_other_incident_and_symlinks(self):
        row, _ = self.event(image=True)
        other, _ = self.event(track=8, image=True)
        for reference in ('../../secrets', 'event_snapshots/../../secret.jpg', other['snapshot_path']):
            with closing(self.db._connect()) as connection, connection:
                connection.execute('UPDATE behaviour_events SET snapshot_path=? WHERE id=?', (reference, row['id']))
            self.assertEqual(self.get(f'/api/mobile/incidents/{row["id"]}/evidence').status_code, 404)
        path = self.snapshots.resolve(other['snapshot_path'])
        path.unlink()
        path.symlink_to(self.db.path)
        self.assertEqual(self.get(f'/api/mobile/incidents/{other["id"]}/evidence').status_code, 404)

    def test_review_updates_same_master_and_alert_and_is_idempotent(self):
        row, _ = self.event()
        url = f'/api/mobile/incidents/{row["id"]}/review'
        for _ in range(2):
            response = self.client.post(url, json={}, headers=self.headers,
                                        environ_overrides={'REMOTE_ADDR':'192.168.1.20'})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json['incident']['reviewed'])
        self.assertEqual(self.db.get_alerts()[0]['status'], 'Reviewed')
        self.assertEqual(self.db.get_event_by_id(row['id'])['status'], 'Reviewed')
        self.assertEqual(len(self.db.get_all_events()), 1)
        self.assertEqual(self.client.post(url, json={'status':'New'}, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post('/api/mobile/incidents/99999/review', json={}, headers=self.headers).status_code, 404)

    def test_review_without_alert_does_not_recreate_it_and_new_behaviour_reopens(self):
        row, event = self.event()
        self.db.delete_alert(self.db.get_alerts()[0]['id'])
        self.assertTrue(self.client.post(f'/api/mobile/incidents/{row["id"]}/review', json={}, headers=self.headers).json['incident']['reviewed'])
        self.assertEqual(self.db.get_alerts(), [])
        event['behaviours'] = ['Intrusion','Loitering']
        self.db.save_behaviour_event(event,.95)
        self.assertFalse(self.get(f'/api/mobile/incidents/{row["id"]}').json['incident']['reviewed'])
        self.assertEqual(self.db.get_alerts(), [])

    def test_today_count_uses_report_local_midnight_and_combined_incidents_once(self):
        now = datetime(2026,12,12,12,tzinfo=ZoneInfo('Asia/Kuala_Lumpur'))
        self.event(1, at='2026-12-11T23:59:59+08:00')
        self.event(2, at='2026-12-11T16:00:00+00:00', names=['Intrusion','Loitering'])
        self.event(3, at='2026-12-12T23:59:59+08:00')
        self.event(4, at='2026-12-13T00:00:00+08:00')
        summary = self.db.incident_summary(now)
        self.assertEqual(summary['today'], 2)
        self.assertEqual(summary['today'], self.db.get_report_data('today',now)['summary']['abnormal_count'])

    def test_revoked_device_cannot_access_any_step_two_route(self):
        row,_ = self.event(image=True)
        self.store.revoke(self.registration['device']['device_id'])
        for suffix in ('status','incidents',f'incidents/{row["id"]}',f'incidents/{row["id"]}/evidence'):
            self.assertEqual(self.get('/api/mobile/' + suffix).status_code, 401)
        self.assertEqual(self.client.post(f'/api/mobile/incidents/{row["id"]}/review',json={},headers=self.headers).status_code,401)

    def test_laptop_only_routes_stay_blocked_even_with_bearer(self):
        for path in ('/','/api/status','/api/settings','/api/alerts','/evidence/a.jpg',
                     '/static/event_snapshots/test.jpg','/api/mobile/devices','/api/mobile/unknown'):
            self.assertEqual(self.get(path).status_code, 403)
        for path in ('/api/mobile/pairing/generate','/api/mobile/devices/test/revoke',
                     '/api/history/delete-all','/api/monitoring/start','/api/video/start'):
            response = self.client.post(path,json={},headers=self.headers,environ_overrides={'REMOTE_ADDR':'192.168.1.20'})
            self.assertEqual(response.status_code,403)

    def test_storage_failures_are_clean_json_not_empty_success(self):
        with patch.object(self.db, '_connect', side_effect=sqlite3.OperationalError('test unavailable')):
            for path in ('/api/mobile/status','/api/mobile/incidents','/api/mobile/incidents/1'):
                response = self.get(path)
                self.assertEqual(response.status_code, 503)
                self.assertFalse(response.json['success'])
                self.assertNotIn('test unavailable', response.get_data(as_text=True))


if __name__ == '__main__': unittest.main()
