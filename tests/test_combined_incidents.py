"""Manual-only synthetic incident checks; no Flask, camera, or model imports.

Authored for the user to run later. The agent does not execute these tests.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import numpy as np

from behaviour_detector import IntrusionManager
from database import Database
from incident_manager import IncidentGrouper, behaviour_names
from snapshot_store import SnapshotStore


class CombinedIncidentTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.store = SnapshotStore(root / 'static')
        self.database = Database(root / 'test.db', snapshots=self.store)
        self.manager = IntrusionManager(database=self.database, snapshots=self.store)
        self.session = self.manager.new_session('Test Camera')
        self.session.confidences = {7: .9, 8: .8}
        self.start = datetime(2026, 12, 4, 10, 42, 10, tzinfo=timezone.utc)
        self.frame = np.zeros((200, 400, 3), dtype=np.uint8)

    def event(self, kind, seconds=0, identity=7, session='session-a', camera='Test Camera'):
        return dict(event_id=uuid4().hex, session_id=session, camera=camera, person_id=identity,
                    event_type=kind, timestamp=(self.start + timedelta(seconds=seconds)).isoformat())

    def trigger(self, kind, seconds=0, identity=7, score=None):
        event = self.event(kind, seconds, identity)
        self.session.save_behaviour_event(event)
        self.session.evidence_frames.last_score = score
        with patch.object(self.session.evidence_frames, 'select', return_value=self.frame if score is not None else None):
            self.session.finish_frame(self.frame)
        return event

    def test_three_behaviours_one_row_alert_and_image_preserve_first_time(self):
        self.trigger('Intrusion')
        first = self.database.get_alerts()[0]
        self.trigger('Unusual Movement', 4)
        self.trigger('Loitering', 8)
        self.trigger('Intrusion', 9)
        alerts = self.database.get_alerts()
        events = self.database.get_recent_events()
        self.assertEqual((len(alerts), len(events)), (1, 1))
        self.assertEqual(alerts[0]['id'], first['id'])
        self.assertEqual(alerts[0]['timestamp'], first['timestamp'])
        self.assertEqual(alerts[0]['event_type'], 'Intrusion, Loitering, Unusual Movement')
        self.assertEqual(alerts[0]['severity'], 'High')
        self.assertEqual(events[0]['snapshot_path'], alerts[0]['snapshot_path'])
        self.assertEqual(alerts[0]['snapshot_path'], first['snapshot_path'])
        self.assertEqual(len(list(self.store.folder.glob('*.jpg'))), 1)
        self.assertEqual(self.database.get_dashboard_statistics()['abnormal_count'], 1)
        self.assertEqual(self.database.get_alert_summary()['abnormal_count'], 1)
        report = self.database.get_report_data('all', now=self.start)
        self.assertEqual(len(report['recent_incidents']), 1)
        self.assertEqual(report['events'], {'Intrusion': 1, 'Loitering': 1, 'Unusual Movement': 1})
        self.assertEqual(sum(day['events'] for day in report['trend']), 1)

    def test_fixed_window_different_ids_sessions_and_cameras_do_not_merge(self):
        grouper = IncidentGrouper(window=10)
        first = grouper.add(self.event('Intrusion'), .9)['event']['event_id']
        self.assertEqual(grouper.add(self.event('Loitering', 8), .9)['event']['event_id'], first)
        self.assertEqual(grouper.add(self.event('Intrusion', 10), .9)['event']['event_id'], first)
        self.assertNotEqual(grouper.add(self.event('Intrusion', 10.1), .9)['event']['event_id'], first)
        for change in ({'identity': 8}, {'session': 'another-session'}, {'camera': 'Another Camera'}):
            isolated = IncidentGrouper()
            initial = isolated.add(self.event('Intrusion'), .9)['event']['event_id']
            self.assertNotEqual(isolated.add(self.event('Loitering', 1, **change), .9)['event']['event_id'], initial)
        self.trigger('Intrusion')
        self.trigger('Loitering', 8)
        self.trigger('Intrusion', 9, identity=8)
        self.trigger('Intrusion', 11)
        self.assertEqual(len(self.database.get_alerts()), 3)
        self.assertEqual(len(list(self.store.folder.glob('*.jpg'))), 3)

    def test_review_only_reopens_when_a_new_behaviour_is_added(self):
        self.trigger('Intrusion')
        alert = self.database.get_alerts()[0]
        self.database.mark_alert_reviewed(alert['id'])
        self.trigger('Intrusion', 1)
        self.assertEqual(self.database.get_alerts()[0]['status'], 'Reviewed')
        self.trigger('Loitering', 2)
        updated = self.database.get_alerts()[0]
        self.assertEqual(updated['id'], alert['id'])
        self.assertEqual(updated['status'], 'New')
        self.assertEqual(behaviour_names(updated['event_type']), ['Intrusion', 'Loitering'])

    def test_only_noticeably_better_evidence_replaces_the_same_file(self):
        with patch.object(self.store, 'capture', wraps=self.store.capture) as capture:
            self.trigger('Intrusion', score=100)
            path = self.database.get_alerts()[0]['snapshot_path']
            self.trigger('Loitering', 2, score=110)
            self.assertEqual(capture.call_count, 1)
            self.trigger('Unusual Movement', 4, score=150)
            self.assertEqual(capture.call_count, 2)
            self.assertTrue(capture.call_args.kwargs['replace'])
        self.assertEqual(self.database.get_alerts()[0]['snapshot_path'], path)
        self.assertEqual(len(list(self.store.folder.glob('*.jpg'))), 1)
        self.assertEqual(list(self.store.folder.glob('*.tmp')), [])

    def test_failure_and_stale_retry_do_not_split_or_remove_new_behaviours(self):
        old = self.event('Intrusion')
        self.session.save_behaviour_event(old)
        with patch.object(self.database, '_connect', side_effect=OSError('Temporary storage outage')):
            self.session.finish_frame(self.frame)
        self.assertEqual(len(self.database._pending), 1)
        stale = list(self.database._pending.values())[0]
        self.trigger('Loitering', 2)
        self.assertEqual(len(self.database._pending), 0)
        self.database.save_behaviour_event(*stale)
        self.assertEqual(len(self.database.get_alerts()), 1)
        self.assertEqual(self.database.get_alerts()[0]['event_type'], 'Intrusion, Loitering')
        self.assertEqual(len(list(self.store.folder.glob('*.jpg'))), 1)

    def test_deleted_incident_evidence_cleanup_and_legacy_single_rows(self):
        self.trigger('Intrusion')
        self.trigger('Loitering', 2)
        event = self.database.get_recent_events()[0]
        alert = self.database.get_alerts()[0]
        self.database.delete_alert(alert['id'])
        self.assertIsNotNone(self.store.resolve(event['snapshot_path']))
        self.database.delete_event(event['id'])
        self.assertIsNone(self.store.resolve(event['snapshot_path']))
        self.database.save_behaviour_event(self.event('Intrusion', 20), .9)
        self.assertEqual(self.database.get_alerts()[0]['event_type'], 'Intrusion')


if __name__ == '__main__':
    unittest.main()
