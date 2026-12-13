"""Person-only entry transitions and real YOLO/Flask intrusion integration."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from app import app, detector, intrusion
from behaviour_detector import IntrusionManager
from tracker import TrackingSession
from video_source import VideoSource
from ultralytics.engine.results import Results
from ultralytics.utils import ASSETS


class IntrusionTests(unittest.TestCase):
    def setUp(self):
        self.manager = IntrusionManager((.5, .2, .9, .9), lost_buffer=3, event_limit=3)
        self.session = self.manager.new_session('Test Camera')
        self.manager.start_monitoring()
        self.image = np.zeros((200, 400, 3), dtype=np.uint8)

    def result(self, inside=True, cls=0, identity=7, tracked=True):
        x = 280 if inside else 80
        row = [x-20, 30, x+20, 160, identity, .9, cls] if tracked else [x-20, 30, x+20, 160, .9, cls]
        return Results(self.image, path='', names={0: 'person', 2: 'car'},
                       boxes=np.array([row], dtype=np.float32))

    def process(self, **kwargs):
        return self.session.annotate(self.image, self.result(**kwargs))

    def test_outside_entry_stay_exit_reentry_and_person_id(self):
        self.process(inside=False)
        self.assertEqual(self.manager.status()['intrusion_status'], 'normal')
        self.assertEqual(len(self.manager.events), 0)
        output, ids = self.process()
        self.assertEqual(ids, {7})
        self.assertFalse(np.array_equal(output, self.image))
        self.assertEqual(self.manager.status()['intrusion_person_ids'], [7])
        for _ in range(8):
            self.process()
        self.assertEqual(len(self.manager.events), 1)
        first = self.manager.recent_events()[0]
        self.assertEqual(first['person_id'], 7)
        self.assertEqual(first['camera'], 'Test Camera')
        self.assertEqual(first['event_type'], 'Intrusion')
        self.assertIn('timestamp', first)
        self.process(inside=False)
        self.assertEqual(self.manager.status()['intrusion_status'], 'normal')
        self.assertEqual(self.manager.events[0]['status'], 'resolved')
        self.process()
        self.assertEqual(len(self.manager.events), 2)
        self.assertNotEqual(self.manager.events[0]['event_id'], self.manager.events[1]['event_id'])

    def test_vehicle_and_untracked_person_never_trigger(self):
        self.process(cls=2)
        self.process(tracked=False)
        self.assertEqual(len(self.manager.events), 0)
        self.assertEqual(self.manager.status()['intrusion_person_ids'], [])

    def test_bottom_centre_and_boundary_rule_scale_with_frame(self):
        self.assertTrue(self.session.is_inside_zone((200, 40), 400, 200))
        self.assertTrue(self.session.is_inside_zone((360, 180), 400, 200))
        self.assertFalse(self.session.is_inside_zone((199, 160), 400, 200))
        # Box centre is above the zone; its foot point is inside and must trigger.
        result = Results(self.image, path='', names={0: 'person'},
                         boxes=np.array([[260, 0, 300, 50, 3, .9, 0]], dtype=np.float32))
        self.assertEqual(self.session.annotate(self.image, result)[1], {3})
        self.assertTrue(self.session.is_inside_zone((400, 80), 800, 400))

    def test_brief_missing_track_does_not_duplicate_and_expired_state_is_removed(self):
        self.process()
        empty = Results(self.image, path='', names={0: 'person'}, boxes=np.empty((0, 6), dtype=np.float32))
        for _ in range(2):
            self.session.annotate(self.image, empty)
        self.assertEqual(self.manager.events[0]['status'], 'temporarily_lost')
        self.process()
        self.assertEqual(len(self.manager.events), 1)
        for _ in range(4):
            self.session.annotate(self.image, empty)
        self.assertEqual(self.manager.events[0]['status'], 'ended')
        self.assertEqual(self.session.people, {})

    def test_failure_preserves_original_frame_logs_and_recovers(self):
        with patch.object(self.session, 'draw_zone', side_effect=RuntimeError('test draw failure')):
            with self.assertLogs('behaviour_detector', level='WARNING'):
                output, ids = self.process()
            self.assertIs(output, self.image)
            self.assertEqual(ids, set())
            self.assertEqual(self.manager.status()['behaviour_monitoring'], 'error')
        self.process()
        self.assertEqual(self.manager.status()['behaviour_monitoring'], 'active')
        self.assertEqual(len(self.manager.events), 1)

    def test_missing_tracker_suppresses_intrusions_and_session_cleanup(self):
        self.session.annotate(self.image, self.result(), tracking_available=False)
        self.assertEqual(len(self.manager.events), 0)
        self.assertEqual(self.manager.status()['behaviour_monitoring'], 'waiting_for_tracking')
        self.process()
        self.manager.close_session(self.session)
        self.assertEqual(self.manager.events[0]['status'], 'stopped')
        self.assertEqual(self.manager.status()['behaviour_monitoring'], 'stopped')

    def test_memory_is_bounded_and_sessions_do_not_share_person_state(self):
        for _ in range(5):
            self.process(); self.process(inside=False)
        self.assertEqual(len(self.manager.events), 3)
        other = self.manager.new_session('Other Camera')
        other.annotate(self.image, self.result())
        self.assertNotEqual(self.manager.events[-1]['session_id'], self.session.session_id)
        copied = self.manager.recent_events()
        copied[0]['status'] = 'tampered'
        self.assertNotEqual(self.manager.events[-1]['status'], 'tampered')


class IntrusionIntegrationTests(unittest.TestCase):
    def test_real_yolo_tracker_overlay_and_flask_stream(self):
        bus = cv2.resize(cv2.imread(str(ASSETS / 'bus.jpg')), (608, 800))
        manager = IntrusionManager((.55, .20, .95, .95))
        session = manager.new_session('Person/bus fixture')
        manager.start_monitoring()
        tracker = TrackingSession()
        try:
            for _ in range(4):
                with patch('yolo_detector.cv2.putText', wraps=cv2.putText) as draw:
                    output = detector.annotate(bus.copy(), tracker=tracker, behaviour=session)
                    labels = [call.args[1] for call in draw.call_args_list]
                self.assertIn('RESTRICTED ZONE', labels)
                self.assertIn('INTRUSION DETECTED', labels)
                self.assertTrue(any(label.startswith('Person ID ') and label.endswith('%') for label in labels))
                self.assertTrue(any(label.startswith('Bus ID ') and label.endswith('%') for label in labels))
            self.assertEqual(len(manager.events), 1)
            self.assertEqual(manager.status()['intrusion_person_ids'], [manager.events[0]['person_id']])
            cv2.imwrite('/tmp/visionguard-intrusion-verified.jpg', output)
        finally:
            tracker.close()
            manager.close_session(session)

        with TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.mp4'
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'mp4v'), 15, (608, 800))
            self.assertTrue(writer.isOpened())
            for _ in range(3):
                writer.write(bus)
            writer.release()
            source = VideoSource(path)
            from database import Database
            test_database = Database(Path(directory) / 'test.db')
            with patch('app.video_source', source), patch('app.database', test_database), \
                    patch.object(intrusion, 'database', test_database), app.test_client() as client:
                intrusion.clear_zone()
                prepared = source.open()
                with patch.object(source, 'claim_prepared', return_value=prepared):
                    response = client.get('/video_feed', buffered=False)
                self.assertEqual(response.status_code, 200)
                iterator = iter(response.response)
                self.assertEqual(client.get('/api/status').json['behaviour_monitoring'], 'stopped')
                self.assertEqual(client.post('/api/monitoring/start').status_code, 409)
                self.assertEqual(client.post('/api/zone/setup').status_code, 200)
                saved = client.post('/api/zone', json={'zone': [.55, .20, .95, .95]})
                self.assertEqual(saved.json['restricted_zone'], 'ready')
                self.assertFalse(saved.json['monitoring_enabled'])
                self.assertEqual(client.post('/api/monitoring/start').status_code, 200)
                for _ in range(5):  # Includes rewind: both tracker and zone state must reset.
                    self.assertTrue(next(iterator).startswith(b'--frame'))
                status = client.get('/api/video/status').json
                self.assertEqual(status['behaviour_monitoring'], 'active')
                self.assertEqual(status['intrusion_status'], 'intrusion_detected')
                self.assertTrue(status['intrusion_events'])
                with patch('behaviour_detector.IntrusionSession.detect_intrusion', side_effect=RuntimeError('test')):
                    self.assertTrue(next(iterator).startswith(b'--frame'))
                    self.assertEqual(client.get('/api/status').json['behaviour_monitoring'], 'error')
                    self.assertEqual(client.get('/api/status').json['ai'], 'active')
                response.close()
                self.assertEqual(intrusion.status()['behaviour_monitoring'], 'stopped')
                self.assertFalse(intrusion.sessions)
                self.assertFalse(source._captures)
                for url in ('/', '/live', '/detections', '/alerts', '/history', '/reports', '/settings', '/users', '/api/status', '/health'):
                    self.assertEqual(client.get(url).status_code, 200)
                self.assertIn('intrusion-event-rows', client.get('/live').text)
                intrusion.clear_zone()
