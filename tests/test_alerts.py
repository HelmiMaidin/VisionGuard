"""Step 10 checks, provided for manual execution only. Uses temporary databases."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from app import app, alert_payload
from database import Database


class AlertTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'test.db'
        self.db = Database(self.path)

    def event(self, kind='Intrusion'):
        return dict(event_id=uuid4().hex, session_id='test', event_type=kind,
                    person_id=4, timestamp='2026-10-31T09:20:00+00:00',
                    camera='Test Camera', status='active')

    def test_three_types_create_one_linked_alert_each_and_retry_cannot_duplicate(self):
        for kind in ('Intrusion', 'Loitering', 'Unusual Movement'):
            event = self.event(kind)
            for _ in range(20):
                self.assertTrue(self.db.save_behaviour_event(event, .91))
        alerts = self.db.get_alerts()
        self.assertEqual(len(alerts), 3)
        self.assertEqual(len(self.db.get_all_events()), 3)
        self.assertEqual(self.db.get_new_alert_count(), 3)
        self.assertEqual(self.db.get_alert_summary()['abnormal_count'], 3)
        for record in alerts:
            self.assertEqual(record['status'], 'New')
            self.assertEqual(record['tracking_id'], 4)
            self.assertAlmostEqual(record['confidence'], .91)
            self.assertIsNone(record['snapshot_path'])
            self.assertTrue(record['timestamp'].endswith('+08:00'))
            self.assertTrue(record['message'])
            self.assertEqual(self.db.create_alert(record['event_id']), record['id'])
        self.assertEqual(len(self.db.get_alerts()), 3)

    def test_new_episode_gets_new_alert_and_severity_uses_config(self):
        database = Database(self.path, severity={'Intrusion': 'Low'})
        database.save_behaviour_event(self.event())
        database.save_behaviour_event(self.event())
        self.assertEqual(len(database.get_alerts()), 2)
        self.assertTrue(all(row['severity'] == 'Low' for row in database.get_alerts()))

    def test_normal_detections_never_create_alerts(self):
        self.db.save_detections([dict(object_class='person', tracking_id=4, confidence=.91,
                                      camera_source='Test Camera', session_id='test')])
        self.assertEqual(self.db.get_alerts(), [])
        self.assertEqual(self.db.get_new_alert_count(), 0)
        self.assertIsNone(self.db.create_alert(9999))

    def test_alert_failure_rolls_back_then_pending_retry_commits_both(self):
        event = self.event()
        with patch.object(self.db, '_insert_alert', side_effect=sqlite3.OperationalError('test locked')):
            with self.assertLogs('database', level='WARNING'):
                self.assertFalse(self.db.save_behaviour_event(event))
        self.assertEqual(self.db.get_all_events(), [])
        self.assertEqual(self.db.get_alerts(), [])
        self.assertEqual(self.db.status()['database_pending_events'], 1)
        self.db.retry_pending_events()
        self.assertEqual(len(self.db.get_all_events()), 1)
        self.assertEqual(len(self.db.get_alerts()), 1)
        self.assertEqual(self.db.status()['database_pending_events'], 0)

    def test_review_is_idempotent_updates_linked_history_and_survives_reopen(self):
        self.db.save_behaviour_event(self.event())
        record = self.db.get_alerts()[0]
        self.assertTrue(self.db.mark_alert_reviewed(record['id']))
        self.assertTrue(self.db.mark_alert_reviewed(record['id']))
        self.assertFalse(self.db.mark_alert_reviewed(9999))
        reopened = Database(self.path)
        self.assertEqual(reopened.get_new_alert_count(), 0)
        self.assertEqual(reopened.get_alert_by_id(record['id'])['status'], 'Reviewed')
        self.assertEqual(reopened.get_event_by_id(record['event_id'])['status'], 'Reviewed')

    def test_cursor_batches_do_not_skip_a_burst_and_initial_poll_is_quiet(self):
        for _ in range(105):
            self.db.save_behaviour_event(self.event())
        initial = self.db.get_alert_state()
        self.assertEqual(initial['new_alerts'], [])
        first = self.db.get_alert_state(after_id=0)
        self.assertEqual(len(first['new_alerts']), 100)
        self.assertEqual([row['id'] for row in first['new_alerts']], list(range(1, 101)))
        second = self.db.get_alert_state(after_id=first['next_cursor'])
        self.assertEqual([row['id'] for row in second['new_alerts']], list(range(101, 106)))

    def test_existing_events_are_not_backfilled_as_new_alerts_on_upgrade(self):
        self.db.save_behaviour_event(self.event())
        with sqlite3.connect(self.path) as connection:
            connection.execute('DROP TABLE alerts')
        reopened = Database(self.path)
        self.assertEqual(len(reopened.get_all_events()), 1)
        self.assertEqual(reopened.get_alerts(), [])

    def test_api_pages_review_validation_and_storage_failure(self):
        event = self.event()
        event['camera'] = '<script>unsafe()</script>'
        self.db.save_behaviour_event(event)
        with patch('app.database', self.db), app.test_client() as client:
            for path in ('/', '/live', '/detections', '/alerts', '/history', '/reports', '/settings', '/users'):
                self.assertEqual(client.get(path).status_code, 200)
            self.assertIn('&lt;script&gt;', client.get('/alerts').text)
            self.assertNotIn('id="alert-list"', client.get('/alerts').text)
            self.assertIn('id="abnormal-activity-count">1', client.get('/').text)
            self.assertEqual(client.get('/api/alerts/count').json['new_count'], 1)
            record = client.get('/api/alerts').json['alerts'][0]
            self.assertEqual(client.get('/api/alerts/recent').status_code, 200)
            self.assertEqual(client.get('/api/alerts/' + str(record['id'])).json['alert']['event_id'], record['event_id'])
            self.assertEqual(client.get('/api/alerts/9999').status_code, 404)
            for query in ('?after_id=-1', '?after_id=bad', '?limit=0'):
                self.assertEqual(client.get('/api/alerts' + query).status_code, 400)
            url = '/api/alerts/' + str(record['id']) + '/review'
            self.assertEqual(client.post(url).status_code, 400)
            response = client.post(url, json={})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json['new_count'], 0)
            self.assertEqual(response.json['alert']['status'], 'Reviewed')
            self.assertEqual(client.get('/api/status').status_code, 200)
            with patch.object(self.db, '_connect', side_effect=sqlite3.OperationalError('test offline')):
                with self.assertLogs('database', level='WARNING'):
                    self.assertEqual(client.get('/api/alerts').status_code, 503)
                self.assertEqual(client.get('/alerts').status_code, 200)

    def test_snapshot_url_only_allows_existing_static_images(self):
        static = Path(self.directory.name) / 'static'
        static.mkdir()
        from snapshot_store import SnapshotStore
        store = SnapshotStore(static)
        name = 'intrusion_20261213_120000_track1_' + 'a' * 32 + '.jpg'
        store.folder.mkdir()
        (store.folder / name).write_bytes(b'test image placeholder')
        reference = 'event_snapshots/' + name
        with patch('app.snapshots', store), app.test_request_context():
            self.assertIsNotNone(alert_payload({'snapshot_path': reference})['snapshot_url'])
            for path in ('../test.db', 'missing.png', '/etc/passwd', 'https://example.org/photo.png'):
                self.assertIsNone(alert_payload({'snapshot_path': path})['snapshot_url'])


if __name__ == '__main__':
    unittest.main()
