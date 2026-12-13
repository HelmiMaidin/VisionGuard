"""User-run synthetic checks only. No Flask, webcam, or model weights are used."""
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import numpy as np

from behaviour_detector import IntrusionManager
from database import Database, DetectionRecorder
from snapshot_store import SnapshotStore


class MasterDeletionTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = SnapshotStore(self.root / 'static')
        self.database = Database(self.root / 'test.db', snapshots=self.store)
        self.image = np.full((120, 160, 3), 75, dtype=np.uint8)

    def detection(self, track=7, session='recorder-a'):
        self.database.save_detections([dict(object_class='person', tracking_id=track,
            confidence=.9, camera_source='Camera', session_id=session)])
        return self.database.incident_detection(session, track, 'Camera')

    def event(self, detection=None, track=7):
        event = dict(event_id=uuid4().hex, session_id='tracking-session', event_type='Intrusion',
                     person_id=track, camera='Camera', timestamp=datetime.now(timezone.utc).isoformat())
        event['snapshot_path'] = self.store.capture(self.image, event)
        if detection is not None:
            event.update(detection_id=detection['id'], detection_session_id=detection['session_id'])
        self.database.save_behaviour_event(event, .9)
        stored = next(row for row in self.database.get_recent_events() if row['event_id'] == event['event_id'])
        return event, stored

    def links(self):
        with closing(self.database._connect()) as connection:
            return list(connection.execute('SELECT * FROM incident_detections'))

    def test_selected_master_removes_only_actual_children_and_its_image(self):
        detection = self.detection()
        first, master = self.event(detection)
        # Same track in another recorder session is unrelated and must survive.
        other_detection = self.detection(session='recorder-b')
        other, other_master = self.event(other_detection)
        result = self.database.delete_events([master['id']])
        self.assertEqual(result['deleted'], 1)
        self.assertEqual(result['linked_alerts_deleted'], 1)
        self.assertEqual(result['linked_detections_deleted'], 1)
        self.assertIsNone(self.store.resolve(first['snapshot_path']))
        self.assertIsNotNone(self.store.resolve(other['snapshot_path']))
        self.assertEqual([row['id'] for row in self.database.get_recent_events()], [other_master['id']])
        self.assertEqual([row['id'] for row in self.database.get_recent_detections()], [other_detection['id']])

    def test_shared_detection_survives_until_last_master_is_deleted(self):
        detection = self.detection()
        first, one = self.event(detection)
        second, two = self.event(detection)
        self.database.delete_event(one['id'])
        self.assertEqual(len(self.database.get_recent_detections()), 1)
        self.assertEqual(len(self.links()), 1)
        self.assertIsNone(self.store.resolve(first['snapshot_path']))
        self.assertIsNotNone(self.store.resolve(second['snapshot_path']))
        self.database.delete_event(two['id'])
        self.assertEqual(self.database.get_recent_detections(), [])
        self.assertEqual(self.links(), [])

    def test_alert_selected_and_all_do_not_delete_master_detection_or_image(self):
        event, master = self.event(self.detection())
        self.database.delete_alerts([self.database.get_alerts()[0]['id']])
        # Later grouped updates must not recreate an explicitly deleted alert.
        event['event_type'] = 'Intrusion, Loitering'
        event['behaviours'] = ['Intrusion', 'Loitering']
        self.database.save_behaviour_event(event, .9)
        self.assertEqual(self.database.get_alerts(), [])
        other, _ = self.event(self.detection(track=8), track=8)
        self.database.delete_all_alerts()
        self.assertEqual(len(self.database.get_recent_events()), 2)
        self.assertEqual(len(self.database.get_recent_detections()), 2)
        self.assertIsNotNone(self.store.resolve(event['snapshot_path']))
        self.assertIsNotNone(self.store.resolve(other['snapshot_path']))

    def test_detection_selected_and_all_do_not_remove_history_alerts_or_images(self):
        detection = self.detection()
        event, _ = self.event(detection)
        self.database.delete_detections([detection['id']])
        self.assertEqual(self.links(), [])
        self.assertEqual(len(self.database.get_recent_events()), 1)
        self.assertEqual(len(self.database.get_alerts()), 1)
        self.database.delete_all_detections()
        self.assertIsNotNone(self.store.resolve(event['snapshot_path']))

    def test_master_all_retains_unlinked_observations_and_blocks_stale_retry(self):
        first, _ = self.event(self.detection())
        self.event(self.detection(track=8), track=8)
        unrelated = self.detection(track=9)
        self.database.delete_all_events()
        self.database.save_behaviour_event(first, .9)
        self.assertEqual(self.database.get_recent_events(), [])
        self.assertEqual(self.database.get_alerts(), [])
        self.assertEqual([row['id'] for row in self.database.get_recent_detections()], [unrelated['id']])
        self.assertEqual(list(self.store.folder.glob('*.jpg')), [])
        # A genuinely later incident can still be saved.
        future = dict(first, event_id=uuid4().hex,
                      timestamp=(datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat(), snapshot_path=None)
        self.assertTrue(self.database.save_behaviour_event(future, .9))
        self.assertEqual(len(self.database.get_recent_events()), 1)

    def test_missing_image_and_wrong_owner_paths_are_safe(self):
        event, master = self.event(self.detection())
        self.store.resolve(event['snapshot_path']).unlink()
        self.assertIsNotNone(self.database.delete_event(master['id']))
        owner, _ = self.event()
        foreign, foreign_master = self.event()
        wrong_path = foreign['snapshot_path']
        # Corrupt/mismatched references must not grant permission to delete another JPEG.
        with closing(self.database._connect()) as connection, connection:
            connection.execute('UPDATE behaviour_events SET snapshot_path=? WHERE id=?',
                               (owner['snapshot_path'], foreign_master['id']))
            connection.execute('UPDATE alerts SET snapshot_path=? WHERE event_id=?',
                               (owner['snapshot_path'], foreign_master['id']))
        self.database.delete_event(foreign_master['id'])
        self.assertIsNotNone(self.store.resolve(owner['snapshot_path']))
        self.assertIsNotNone(self.store.resolve(wrong_path))  # Unreferenced but not owned by supplied path.

    def test_failed_master_delete_keeps_rows_evidence_and_retry_permission(self):
        event, master = self.event(self.detection())
        with patch.object(self.database, '_connect', side_effect=OSError('Temporary storage failure')):
            self.assertIsNone(self.database.delete_event(master['id']))
        self.assertFalse(self.database.is_incident_deleted(event))
        self.assertIsNotNone(self.store.resolve(event['snapshot_path']))
        self.assertEqual(len(self.database.get_recent_events()), 1)
        self.assertEqual(len(self.database.get_alerts()), 1)
        self.assertEqual(len(self.database.get_recent_detections()), 1)

    def test_deleted_active_incident_does_not_recreate_its_clean_evidence(self):
        manager = IntrusionManager(database=self.database, snapshots=self.store)
        session = manager.new_session('Camera')
        event = dict(event_id=uuid4().hex, session_id=session.session_id, event_type='Intrusion',
                     person_id=7, camera='Camera', timestamp=datetime.now(timezone.utc).isoformat())
        session.save_behaviour_event(event)
        session.finish_frame(self.image)
        self.database.delete_event(self.database.get_recent_events()[0]['id'])
        session.save_behaviour_event(dict(event, event_id=uuid4().hex, event_type='Loitering'))
        with patch.object(self.store, 'capture', wraps=self.store.capture) as capture:
            session.finish_frame(self.image)
            capture.assert_not_called()
        self.assertEqual(self.database.get_recent_events(), [])
        self.assertEqual(list(self.store.folder.glob('*.jpg')), [])

    def test_clean_fallback_and_recorder_owns_exact_saved_detection_id(self):
        recorder = DetectionRecorder(self.database, 'Camera')
        detection = self.detection(session=recorder.session_id)
        manager = IntrusionManager(database=self.database, snapshots=self.store)
        session = manager.new_session('Camera')
        session.detection_provider = recorder.incident_detection
        event = dict(event_id=uuid4().hex, session_id=session.session_id, event_type='Intrusion',
                     person_id=7, camera='Camera', timestamp=datetime.now(timezone.utc).isoformat())
        session.save_behaviour_event(event)
        with patch.object(session.evidence_frames, 'select', side_effect=ValueError('No selection')), \
             patch.object(self.store, 'capture', wraps=self.store.capture) as capture:
            session.finish_frame(self.image)
        np.testing.assert_array_equal(capture.call_args.args[0], self.image)
        self.assertEqual(self.links()[0]['detection_id'], detection['id'])


if __name__ == '__main__':
    unittest.main()
