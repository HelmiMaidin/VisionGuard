"""Use a controllable monotonic clock; no sleeps or custom tracking algorithm."""
from collections import deque
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from ultralytics.engine.results import Results
from ultralytics.utils import ASSETS

from app import app, detector
from behaviour_detector import IntrusionManager


class LoiteringTests(unittest.TestCase):
    def setUp(self):
        self.manager = IntrusionManager((.5, .2, .9, .95), loitering_threshold=10, loitering_loss_grace=2)
        self.session = self.manager.new_session('Test Camera')
        self.now = 0
        self.session.loitering.clock = lambda: self.now
        self.manager.start_monitoring()
        self.image = np.zeros((200, 400, 3), dtype=np.uint8)

    def frame(self, at, people=None):
        self.now = at
        people = {1: True} if people is None else people
        rows = [[260 if inside else 40, 20, 300 if inside else 80, 170, person_id, .9, 0]
                for person_id, inside in people.items()]
        boxes = np.array(rows, dtype=np.float32).reshape((-1, 7))
        result = Results(self.image, path='', names={0: 'person'}, boxes=boxes)
        return self.session.annotate(self.image, result)

    def test_exact_threshold_one_event_while_staying_then_reset_and_new_event(self):
        for second in range(10):
            self.frame(second)
            self.assertEqual(len(self.manager.loitering_events), 0)
        self.frame(10)
        self.assertEqual(self.manager.status()['loitering_person_ids'], [1])
        event = self.manager.recent_loitering_events()[0]
        self.assertEqual(event['event_type'], 'Loitering')
        self.assertEqual(event['person_id'], 1)
        self.assertEqual(event['dwell_duration'], 10)
        for key in ('entry_time', 'detection_time', 'timestamp', 'camera', 'status'):
            self.assertIn(key, event)
        for second in range(11, 16): self.frame(second)
        self.assertEqual(len(self.manager.loitering_events), 1)
        self.assertEqual(len(self.manager.events), 1)  # Intrusion still deduplicates.
        self.frame(16, {1: False})
        self.assertEqual(self.manager.status()['people_currently_monitored'], 0)
        self.assertEqual(self.manager.loitering_events[0]['status'], 'resolved')
        for second in range(17, 28): self.frame(second)
        self.assertEqual(len(self.manager.loitering_events), 2)
        self.assertEqual(len(self.manager.events), 2)

    def test_leaving_before_threshold_and_reentry_starts_at_zero(self):
        for second in range(6): self.frame(second)
        self.frame(6, {1: False})
        self.assertFalse(self.session.loitering.people)
        self.frame(7)
        self.assertEqual(self.session.dwell_for(1)['dwell_seconds'], 0)
        for second in range(8, 17): self.frame(second)
        self.assertEqual(len(self.manager.loitering_events), 0)
        self.frame(17)
        self.assertEqual(len(self.manager.loitering_events), 1)

    def test_multiple_independent_ids(self):
        for second in range(16):
            self.frame(second, {1: True, 2: True} if second >= 5 else {1: True})
            if second == 10:
                self.assertEqual(self.manager.status()['loitering_person_ids'], [1])
                self.assertEqual(self.session.dwell_for(2)['dwell_seconds'], 5)
        self.assertEqual(self.manager.status()['loitering_person_ids'], [1, 2])
        self.assertEqual(self.manager.status()['people_currently_monitored'], 2)
        self.assertEqual(len(self.manager.loitering_events), 2)

    def test_brief_loss_does_not_reset_or_fire_unseen_and_long_loss_restarts(self):
        for second in range(10): self.frame(second)
        self.frame(9.5, {})
        self.frame(10.1, {})
        self.assertEqual(len(self.manager.loitering_events), 0)
        self.assertEqual(self.manager.status()['people_currently_monitored'], 0)
        self.frame(10.5)
        self.assertEqual(len(self.manager.loitering_events), 1)
        self.assertEqual(self.session.dwell_for(1)['dwell_seconds'], 10.5)
        self.frame(11, {})
        self.frame(13, {})
        self.assertEqual(self.manager.loitering_events[0]['status'], 'ended')
        self.frame(13.1)
        self.assertEqual(self.session.dwell_for(1)['dwell_seconds'], 0)
        self.assertEqual(len(self.manager.loitering_events), 1)

    def test_preview_zone_edit_clear_and_stop_remove_timers_without_touching_ids(self):
        self.frame(0); self.frame(1)
        self.manager.begin_setup()
        self.assertFalse(self.session.loitering.people)
        self.frame(2)
        self.assertFalse(self.session.loitering.people)
        self.manager.save_zone([.5, .2, .9, .95])
        self.manager.start_monitoring(); self.frame(3)
        self.assertEqual(self.session.dwell_for(1)['dwell_seconds'], 0)
        self.manager.stop_monitoring()
        self.assertFalse(self.session.loitering.people)
        self.manager.clear_zone()
        self.assertEqual(self.manager.status()['loitering_detection'], 'stopped')

    def test_loitering_failure_does_not_break_intrusion_or_frame(self):
        with patch.object(self.session.loitering, '_update', side_effect=RuntimeError('test timing failure')):
            with self.assertLogs('loitering_detector', level='WARNING'):
                output, ids = self.frame(0)
        self.assertEqual(ids, {1})
        self.assertEqual(self.manager.status()['intrusion_status'], 'intrusion_detected')
        self.assertEqual(self.manager.status()['loitering_detection'], 'error')
        self.frame(1)
        self.assertEqual(self.manager.status()['loitering_detection'], 'active')

    def test_events_are_bounded(self):
        self.session.loitering.events = deque(maxlen=2)
        for visit in range(3):
            start = visit * 12
            for second in range(11): self.frame(start + second)
            self.frame(start + 11, {1: False})
        self.assertEqual(len(self.session.loitering.events), 2)

    def test_outside_vehicle_and_untracked_person_never_start_timers(self):
        for second in range(12): self.frame(second, {1: False})
        for tracked, cls in ((True, 2), (False, 0)):
            row = [250, 20, 310, 170, 9, .9, cls] if tracked else [250, 20, 310, 170, .9, cls]
            result = Results(self.image, path='', names={0:'person',2:'car'}, boxes=np.array([row],dtype=np.float32))
            self.session.annotate(self.image, result)
        self.assertFalse(self.session.loitering.people)
        self.assertEqual(len(self.manager.loitering_events), 0)

    def test_status_api_and_refresh(self):
        for second in range(11): self.frame(second)
        with patch('app.intrusion', self.manager), app.test_client() as client:
            for path in ('/api/status', '/api/video/status'):
                data = client.get(path).json
                self.assertEqual(data['loitering_status'], 'detected')
                self.assertEqual(data['loitering_threshold'], 10)
                self.assertEqual(data['loitering_person_ids'], [1])
            data = client.get('/api/video/status').json
            self.assertEqual(data['loitering_events'][0]['person_id'], 1)
            self.assertIn('loitering-event-rows', client.get('/live').text)

    def test_real_yolo_tracker_dwell_labels_banners_and_ids(self):
        from tracker import TrackingSession
        bus = cv2.resize(cv2.imread(str(ASSETS / 'bus.jpg')), (608, 800))
        self.manager.save_zone([.55, .2, .95, .95]); self.manager.start_monitoring()
        tracker = TrackingSession()
        try:
            for second in range(12):
                self.now = second
                with patch('yolo_detector.cv2.putText', wraps=cv2.putText) as draw:
                    output = detector.annotate(bus.copy(), tracker=tracker, behaviour=self.session)
                    labels = [call.args[1] for call in draw.call_args_list]
                self.assertTrue(any(label.startswith('Person ID ') and 'Dwell:' in label and '%' in label for label in labels))
                self.assertTrue(any(label.startswith('Bus ID ') for label in labels))
            self.assertIn('INTRUSION DETECTED', labels)
            self.assertIn('LOITERING DETECTED', labels)
            self.assertEqual(len(self.manager.events), 1)
            self.assertEqual(len(self.manager.loitering_events), 1)
            cv2.imwrite('/tmp/visionguard-loitering-verified.jpg', output)
        finally:
            tracker.close()
