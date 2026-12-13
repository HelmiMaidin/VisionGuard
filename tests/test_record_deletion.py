"""Manual-only checks using temporary SQLite files; no real app or camera import."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from database import Database


class RecordDeletionTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Database(Path(self.directory.name) / 'test.db')
        self.database.save_detections([dict(object_class='person', tracking_id=i,
            confidence=.8, camera_source='Test camera', session_id='test') for i in range(1, 4)])
        for i in range(1, 4):
            self.database.save_behaviour_event(self.event(i), .8)

    @staticmethod
    def event(identity):
        return dict(event_id=f'event-{identity}', session_id='test', event_type='Intrusion',
                    person_id=identity, timestamp='2026-11-02T12:00:00+08:00', camera='Test camera')

    def test_empty_and_invalid_selected_requests_never_mean_delete_all(self):
        for method in (self.database.delete_detections, self.database.delete_alerts, self.database.delete_events):
            self.assertEqual(method([])['deleted'], 0)
            for bad in (None, '1', {}, [True], [-1], [0], [1.5], ['1 OR 1=1'], list(range(1, 5002))):
                with self.assertRaises(ValueError):
                    method(bad)
        self.assertEqual(len(self.database.get_recent_detections()), 3)
        self.assertEqual(len(self.database.get_recent_events()), 3)
        self.assertEqual(len(self.database.get_alerts()), 3)

    def test_selected_detections_only_and_persistence(self):
        ids = [row['id'] for row in self.database.get_recent_detections()[:2]]
        result = self.database.delete_detections(ids + ids)
        self.assertEqual(result['deleted'], 2)
        reopened = Database(self.database.path)
        self.assertEqual(len(reopened.get_recent_detections()), 1)
        self.assertEqual(len(reopened.get_recent_events()), 3)
        self.assertEqual(reopened.get_new_alert_count(), 3)
        self.assertEqual(reopened.get_dashboard_statistics()['person_count'], 1)

    def test_deleting_alerts_keeps_events_and_decreases_new_count(self):
        alert = self.database.get_alerts()[0]
        self.assertEqual(self.database.delete_alert(alert['id'])['deleted'], 1)
        self.assertIsNone(self.database.get_alert_by_id(alert['id']))
        self.assertEqual(self.database.get_new_alert_count(), 2)
        self.assertEqual(len(self.database.get_recent_events()), 3)
        self.assertEqual(self.database.get_dashboard_statistics()['abnormal_count'], 3)

    def test_deleting_event_removes_only_its_linked_alert(self):
        event = self.database.get_recent_events()[0]
        result = self.database.delete_event(event['id'])
        self.assertEqual(result, dict(deleted=1, linked_alerts_deleted=1))
        self.assertEqual(len(self.database.get_alerts()), 2)
        self.assertEqual(len(self.database.get_recent_events()), 2)
        self.assertEqual(len(self.database.get_recent_detections()), 3)
        self.assertEqual(self.database.get_dashboard_statistics()['abnormal_count'], 2)
        with closing(self.database._connect()) as connection:
            self.assertEqual(connection.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_failed_event_delete_rolls_back_linked_alert_delete(self):
        with closing(self.database._connect()) as connection, connection:
            connection.execute("CREATE TRIGGER protect_events BEFORE DELETE ON behaviour_events BEGIN SELECT RAISE(ABORT,'test failure'); END")
        with self.assertLogs('database', level='WARNING'):
            self.assertIsNone(self.database.delete_all_events())
        self.assertEqual(len(self.database.get_recent_events()), 3)
        self.assertEqual(len(self.database.get_alerts()), 3)

    def test_delete_all_is_scoped_and_new_alert_ids_do_not_reuse_old_ids(self):
        old_id = self.database.get_alerts()[0]['id']
        self.assertEqual(self.database.delete_all_alerts()['deleted'], 3)
        self.assertEqual(len(self.database.get_recent_events()), 3)
        reopened = Database(self.database.path)
        reopened.save_behaviour_event(self.event(4), .8)
        self.assertGreater(reopened.get_alerts()[0]['id'], old_id)
        self.assertEqual(len(reopened.get_alert_state(after_id=old_id)['new_alerts']), 1)
        self.assertEqual(reopened.delete_all_detections()['deleted'], 3)
        self.assertEqual(len(reopened.get_recent_events()), 4)
        self.assertEqual(reopened.delete_all_events(), dict(deleted=4, linked_alerts_deleted=1))
        self.assertEqual(reopened.get_dashboard_statistics()['abnormal_count'], 0)

    def test_old_alert_schema_is_upgraded_without_losing_records(self):
        self.database.mark_alert_reviewed(self.database.get_alerts()[0]['id'])
        before = self.database.get_alerts()
        # Reproduce the earlier schema in this temporary test database only.
        with closing(self.database._connect()) as connection, connection:
            schema = connection.execute("SELECT sql FROM sqlite_master WHERE name='alerts'").fetchone()['sql']
            rows = [tuple(row) for row in connection.execute('SELECT * FROM alerts ORDER BY id')]
            connection.execute('DROP TABLE alerts')
            connection.execute(schema.replace('AUTOINCREMENT', ''))
            connection.executemany('INSERT INTO alerts VALUES (' + ','.join('?' for _ in rows[0]) + ')', rows)
        reopened = Database(self.database.path)
        self.assertEqual(reopened.get_alerts(), before)
        with closing(reopened._connect()) as connection:
            schema = connection.execute("SELECT sql FROM sqlite_master WHERE name='alerts'").fetchone()['sql']
            self.assertIn('AUTOINCREMENT', schema)
            self.assertEqual(connection.execute('PRAGMA foreign_key_check').fetchall(), [])


if __name__ == '__main__':
    unittest.main()
