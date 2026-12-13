"""Manual-only evidence checks. Temporary files; no Flask, camera, or model weights.

Run only when requested by the user. Importing this file does not run the suite.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import cv2
import numpy as np

from behaviour_detector import IntrusionManager
from database import Database
from snapshot_store import SnapshotStore


class EventEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = SnapshotStore(self.root / 'static')
        self.database = Database(self.root / 'test.db', snapshots=self.store)
        self.frame = np.zeros((200, 400, 3), dtype=np.uint8)

    def event(self, kind='Intrusion'):
        return dict(event_id=uuid4().hex, session_id='test', event_type=kind,
                    person_id=7, timestamp='2026-12-03T14:45:01+00:00', camera='Test Camera')

    def test_all_categories_unique_readable_and_idempotent(self):
        for kind in ('Intrusion', 'Loitering', 'Unusual Movement'):
            event = self.event(kind)
            reference = self.store.capture(self.frame, event)
            self.assertIn('_20261203_224501_track7_', reference)
            self.assertEqual(self.store.capture(self.frame, event), reference)
            self.assertIsNotNone(cv2.imread(str(self.store.resolve(reference))))
        self.assertEqual(len(list(self.store.folder.glob('*.jpg'))), 3)

    def test_new_events_wait_for_final_frame_and_drain_only_once(self):
        manager = IntrusionManager(database=self.database, snapshots=self.store)
        session = manager.new_session('Test Camera')
        session.confidences = {7: .91}
        for kind in ('Intrusion', 'Loitering', 'Unusual Movement'):
            session.save_behaviour_event(self.event(kind))
        self.assertEqual(self.database.get_recent_events(), [])
        # Simulate final annotation: the frame passed to capture must include it.
        annotated = self.frame.copy()
        cv2.rectangle(annotated, (10, 10), (80, 100), (0, 255, 0), 2)
        with patch.object(self.store, 'capture', wraps=self.store.capture) as capture:
            session.finish_frame(annotated)
            session.finish_frame(annotated)
            self.assertEqual(capture.call_count, 1)
            self.assertIs(capture.call_args.args[0], annotated)
        events = self.database.get_recent_events()
        alerts = self.database.get_alerts()
        self.assertEqual(len(events), 1)
        self.assertEqual({row['snapshot_path'] for row in events}, {row['snapshot_path'] for row in alerts})
        self.assertTrue(all(row['confidence'] == .91 for row in events))

    def test_continuous_intrusion_one_image_but_confirmed_reentry_is_new_visit(self):
        manager = IntrusionManager(zone=(.5, .2, .9, .9), database=self.database, snapshots=self.store)
        session = manager.new_session('Test Camera')
        manager.start_monitoring()

        def process(x):
            box = SimpleNamespace(cls=np.array(0), id=np.array(7), is_track=True,
                                  conf=np.array(.9), xyxy=np.array([[x-10, 30, x+10, 150]]))
            result = SimpleNamespace(orig_shape=(200, 400), boxes=[box])
            output, _ = session.annotate(self.frame.copy(), result)
            session.finish_frame(output)

        process(80)
        for _ in range(5):
            process(280)
        self.assertEqual(len(list(self.store.folder.glob('*.jpg'))), 1)
        process(80)
        process(280)
        self.assertEqual(len(list(self.store.folder.glob('*.jpg'))), 2)

    def test_yolo_keeps_live_overlays_but_saves_clean_native_frame(self):
        # Synthetic Results and a fake predictor: no model download or camera access.
        from ultralytics.engine.results import Results
        from yolo_detector import YoloDetector

        result = Results(self.frame, path='', names={0: 'person'},
                         boxes=np.array([[260, 40, 300, 150, 7, .91, 0]], dtype=np.float32))
        detector = YoloDetector('unused-test-model.pt', confidence=.5)
        detector._model = SimpleNamespace(predict=Mock(return_value=[result]),
                                         predictor=SimpleNamespace(_feats=None))
        tracker = SimpleNamespace(started=True, error=None, requires_reid=False,
                                  update=Mock(return_value=result))
        manager = IntrusionManager(zone=(.5, .2, .9, .9), database=self.database, snapshots=self.store)
        session = manager.new_session('Test Camera')
        manager.start_monitoring()
        saved_frames = []
        original_capture = self.store.capture

        def capture(frame, event):
            saved_frames.append(frame.copy())
            return original_capture(frame, event)

        state = {}
        native = np.zeros((400, 800, 3), dtype=np.uint8)
        with patch.object(self.store, 'capture', side_effect=capture), \
             patch('yolo_detector.AI_FRAME_SKIP', 2), \
             patch('yolo_detector.monotonic', return_value=100), \
             patch('yolo_detector.cv2.putText', wraps=cv2.putText) as text:
            output = detector.annotate(self.frame.copy(), tracker=tracker, behaviour=session,
                                       frame_state=state, evidence_frame=native)
            detector.annotate(self.frame.copy(), tracker=tracker, behaviour=session,
                              frame_state=state, evidence_frame=native)
        self.assertEqual(len(saved_frames), 1)
        self.assertEqual(saved_frames[0].shape, native.shape)
        self.assertEqual(output.shape, self.frame.shape)  # Preview processing size unchanged.
        np.testing.assert_array_equal(saved_frames[0], native)
        self.assertTrue(np.any(output))
        self.assertEqual(len(session.evidence_frames.frames), 1)  # Cached frames are not candidates.
        self.assertTrue(any('Person ID 7 - 91%' in call.args[1] for call in text.call_args_list))
        self.assertTrue(any('RESTRICTED ZONE' == call.args[1] for call in text.call_args_list))

    def test_selection_failure_falls_back_to_clean_trigger_frame(self):
        manager = IntrusionManager(database=self.database, snapshots=self.store)
        session = manager.new_session('Test Camera')
        session.save_behaviour_event(self.event())
        with patch.object(session.evidence_frames, 'select', side_effect=ValueError('Selection failure')), \
             patch.object(self.store, 'capture', wraps=self.store.capture) as capture:
            session.finish_frame(self.frame)
        self.assertIs(capture.call_args.args[0], self.frame)
        self.assertIsNotNone(self.database.get_recent_events()[0]['snapshot_path'])

    def test_encoding_failure_still_saves_event_and_alert_without_evidence(self):
        manager = IntrusionManager(database=self.database, snapshots=self.store)
        session = manager.new_session('Test Camera')
        session.save_behaviour_event(self.event())
        with patch('snapshot_store.cv2.imencode', return_value=(False, None)):
            session.finish_frame(self.frame)
        self.assertIsNone(self.database.get_recent_events()[0]['snapshot_path'])
        self.assertEqual(len(self.database.get_alerts()), 1)
        self.assertEqual(list(self.store.folder.glob('*.jpg')), [])

    def test_loitering_and_movement_callbacks_share_one_incident_image(self):
        manager = IntrusionManager(database=self.database, snapshots=self.store,
                                   loitering_threshold=1, movement_threshold=50,
                                   movement_confirm_frames=2)
        session = manager.new_session('Test Camera')
        session.confidences = {7: .9}
        now = [0.0]
        session.loitering.clock = lambda: now[0]
        session.movement.clock = lambda: now[0]
        session.loitering.update({7: True})
        for moment in (1.0, 1.1, 1.2):
            now[0] = moment
            session.loitering.update({7: True})
            session.finish_frame(self.frame)
        self.assertEqual(len(manager.loitering_events), 1)
        # Re-entry is a legitimate new loitering episode.
        session.loitering.update({7: False})
        session.loitering.update({7: True})
        now[0] = 2.3
        session.loitering.update({7: True})
        session.finish_frame(self.frame)
        self.assertEqual(len(manager.loitering_events), 2)
        for offset in range(6):
            now[0] = 3 + offset * .1
            session.movement.update({7: (20 + offset * 20, 150)}, (200, 400))
            session.finish_frame(self.frame)
        self.assertEqual(len(manager.movement_events), 1)
        self.assertEqual(len(list(self.store.folder.glob('*.jpg'))), 1)
        self.assertEqual(self.database.get_recent_events()[0]['event_type'], 'Loitering, Unusual Movement')

    def test_write_failure_does_not_prevent_event_storage(self):
        manager = IntrusionManager(database=self.database, snapshots=self.store)
        session = manager.new_session('Test Camera')
        session.save_behaviour_event(self.event())
        with patch.object(Path, 'open', side_effect=OSError('Simulated write denied')):
            session.finish_frame(self.frame)
        self.assertEqual(len(self.database.get_alerts()), 1)
        self.assertIsNone(self.database.get_recent_events()[0]['snapshot_path'])

    def test_reset_preserves_unfinished_event_without_using_stale_frame(self):
        manager = IntrusionManager(database=self.database, snapshots=self.store)
        session = manager.new_session('Test Camera')
        session.save_behaviour_event(self.event())
        session.reset()
        self.assertIsNone(self.database.get_recent_events()[0]['snapshot_path'])
        session.finish_frame(self.frame)
        self.assertFalse(self.store.folder.exists())

    def test_shared_references_and_pending_retry_protect_files(self):
        event = self.event()
        event['snapshot_path'] = self.store.capture(self.frame, event)
        self.database.save_behaviour_event(event, .9)
        self.database.save_behaviour_event(event, .9)  # SQL retry remains one event/alert.
        alert = self.database.get_alerts()[0]
        self.database.delete_alert(alert['id'])
        self.assertIsNotNone(self.store.resolve(event['snapshot_path']))
        # Another event may share evidence; deleting the first must preserve it.
        other = self.event('Loitering')
        other['snapshot_path'] = event['snapshot_path']
        self.database.save_behaviour_event(other, .9)
        original = next(row for row in self.database.get_recent_events() if row['event_id'] == event['event_id'])
        self.database.delete_event(original['id'])
        self.assertIsNotNone(self.store.resolve(event['snapshot_path']))
        with self.database._lock:
            self.database._pending[event['event_id']] = (dict(event), .9)
        self.database.delete_event(self.database.get_recent_events()[0]['id'])
        self.assertIsNotNone(self.store.resolve(event['snapshot_path']))
        self.database.delete_all_events()
        self.assertIsNone(self.store.resolve(event['snapshot_path']))

    def test_invalid_missing_and_symlink_paths_are_never_served_or_deleted(self):
        event = self.event()
        reference = self.store.capture(self.frame, event)
        outsider = self.root / 'unrelated.jpg'
        outsider.write_bytes(b'unrelated')
        for path in ('../unrelated.jpg', str(outsider), 'event_snapshots/../unrelated.jpg',
                     reference.replace('/', '\\'), 'event_snapshots/unrelated.jpg'):
            self.assertIsNone(self.store.resolve(path))
            self.store.remove(path)
        self.assertTrue(outsider.exists())
        image = self.store.resolve(reference)
        image.unlink()
        image.symlink_to(outsider)
        self.assertIsNone(self.store.resolve(reference))
        self.store.remove(reference)
        self.assertTrue(outsider.exists())


if __name__ == '__main__':
    unittest.main()
