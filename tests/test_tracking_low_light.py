"""Run with: .venv/bin/python -m unittest discover -s tests -v"""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from app import app, low_light
from low_light import LowLightEnhancer
from tracker import TrackingSession
from ultralytics.engine.results import Results


class LowLightTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.full((160, 240, 3), 25, dtype=np.uint8)
        self.frame[:, 120:] = 45
        self.enhancer = LowLightEnhancer()

    def test_off_is_unchanged_and_on_brightens_dim_input_without_mutating_it(self):
        original = self.frame.copy()
        self.enhancer.set_mode('off')
        self.assertIs(self.enhancer.apply(self.frame), self.frame)
        self.enhancer.set_enabled(True)
        output = self.enhancer.apply(self.frame)
        self.assertGreater(output.mean(), self.frame.mean())
        self.assertLess(output.mean(), 100)
        np.testing.assert_array_equal(self.frame, original)
        self.assertEqual(output.shape, self.frame.shape)
        self.assertEqual(output.dtype, np.uint8)

    def test_auto_leaves_well_lit_input_alone_but_on_always_enhances(self):
        bright = np.full_like(self.frame, 180)
        self.assertIs(self.enhancer.apply(bright), bright)
        self.assertEqual(self.enhancer.status()['low_light'], 'not_required')
        self.enhancer.set_mode('on')
        self.assertIsNot(self.enhancer.apply(bright), bright)
        self.assertEqual(self.enhancer.status()['low_light'], 'active')

    def test_default_auto_hysteresis_and_confirmation(self):
        self.assertEqual(self.enhancer.status()['low_light_mode'], 'auto')
        self.assertIsNone(self.enhancer.status()['scene_brightness'])
        def apply(value):
            frame = np.full_like(self.frame, value)
            result = self.enhancer.apply(frame)
            self.assertEqual(self.enhancer.status()['scene_brightness'], value)
            return result
        for value in [54, 55, 54, 60, 54, 54]:
            apply(value)
            self.assertFalse(self.enhancer.status()['low_light_enabled'])
        enhanced = apply(54)
        self.assertGreater(enhanced.mean(), 54)
        self.assertEqual(self.enhancer.status()['low_light'], 'active')
        for value in [55, 60, 75, 76, 74, 76, 76]:
            apply(value)
            self.assertTrue(self.enhancer.status()['low_light_enabled'])
        apply(76)
        self.assertEqual(self.enhancer.status()['low_light'], 'not_required')
        self.assertFalse(self.enhancer.status()['low_light_enabled'])
        for value in [55, 65, 74, 55]:
            apply(value)
            self.assertFalse(self.enhancer.status()['low_light_enabled'])

    def test_off_still_measures_and_reset_retains_mode(self):
        self.enhancer.set_mode('off')
        self.assertIs(self.enhancer.apply(self.frame), self.frame)
        self.assertEqual(self.enhancer.status()['scene_brightness'], 35)
        self.enhancer.reset_scene()
        self.assertIsNone(self.enhancer.status()['scene_brightness'])
        self.assertEqual(self.enhancer.status()['low_light_mode'], 'off')

    def test_invalid_threshold_configuration(self):
        for config in ({'dark_threshold': 75, 'bright_threshold': 55},
                       {'dark_threshold': -1}, {'confirm_frames': 0}):
            with self.assertRaises(ValueError):
                LowLightEnhancer(**config)

    def test_failure_falls_back_then_recovers(self):
        self.enhancer.set_enabled(True)
        with patch('low_light.cv2.LUT', side_effect=RuntimeError('test failure')):
            self.assertIs(self.enhancer.apply(self.frame), self.frame)
        self.assertEqual(self.enhancer.status()['low_light'], 'fallback')
        self.assertIn('normal camera frame', self.enhancer.status()['low_light_message'])
        self.enhancer.apply(self.frame)
        self.assertEqual(self.enhancer.status()['low_light'], 'active')
        self.enhancer.set_enabled(False)
        self.assertEqual(self.enhancer.status()['low_light'], 'off')

    def test_black_frame_does_not_gain_scene_information(self):
        self.enhancer.set_enabled(True)
        black = self.enhancer.apply(np.zeros_like(self.frame))
        self.assertEqual(float(black.std()), 0)
        self.assertLessEqual(int(black.max()), 2)


class TrackingTests(unittest.TestCase):
    def test_turn_confidence_dip_and_36_missing_frames_retain_unique_ids(self):
        session = TrackingSession(buffer_frames=45, match_threshold=.85, fuse_score=False)
        self.assertIsNone(session.error)
        image = np.zeros((480, 640, 3), dtype=np.uint8)
        first = None
        recovered = None
        try:
            for t in range(110):
                rows = [[430, 80, 510, 310, .91, 0], [450, 340, 600, 440, .9, 2]]
                if not 40 <= t < 76:
                    width = max(35, 80 - max(0, t - 12) * 4)
                    center = 150 + min(t, 40) * .6
                    rows.append([center-width/2, 60, center+width/2, 300, .55 if t >= 12 else .94, 0])
                result = Results(image, path='', names={0: 'person', 2: 'car'},
                                 boxes=np.array(rows, dtype=np.float32))
                output = session.update(result)
                self.assertTrue(output.boxes.is_track)
                ids = output.boxes.id.tolist()
                self.assertEqual(len(ids), len(set(ids)))
                for box in output.boxes:
                    if float(box.xyxy[0, 0]) < 300:
                        identity = int(box.id.item())
                        first = identity if first is None else first
                        self.assertEqual(identity, first)
                        if t > 76:
                            recovered = identity
            self.assertEqual(recovered, first)
            self.assertIsNone(session.error)
        finally:
            session.close()


class FlaskTests(unittest.TestCase):
    def setUp(self):
        # The HTTP toggle persists settings; never write the user's real store.
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from database import Database
        from settings_store import SettingsStore
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = SettingsStore(Database(Path(self.temp.name) / 'settings.db'))
        for target in ('app.settings_store', 'app.low_light.settings_provider'):
            value = self.store if target == 'app.settings_store' else self.store.snapshot
            replacement = patch(target, value)
            replacement.start()
            self.addCleanup(replacement.stop)

    def tearDown(self):
        low_light.set_mode('auto')
        low_light.reset_scene()

    def test_toggle_validation_status_and_refresh_without_opening_camera(self):
        with app.test_client() as client, patch('app.video_source.open') as open_camera:
            for payload in ({}, {'enabled': 'true'}, {'enabled': 1}, [], None):
                self.assertEqual(client.post('/api/low-light', json=payload).status_code, 400)
            for enabled in (True, False):
                response = client.post('/api/low-light', json={'enabled': enabled})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json['low_light_enabled'], enabled)
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
                for route in ('/api/status', '/api/video/status'):
                    self.assertEqual(client.get(route).json['low_light_enabled'], enabled)
                page = client.get('/live').text
                self.assertIn(f'value="{"on" if enabled else "off"}" selected', page)
                self.assertIn('id="video-low-light-status"', page)
            for route in ('/', '/live', '/detections', '/alerts', '/history', '/reports', '/settings', '/users', '/health'):
                self.assertEqual(client.get(route).status_code, 200, route)
            open_camera.assert_not_called()

    def test_three_modes_and_invalid_payloads(self):
        with app.test_client() as client:
            for payload in ({'mode': 'night'}, {'mode': True}, {'mode': []},
                            {'mode': 'auto', 'enabled': True}, {'mode': None}):
                self.assertEqual(client.post('/api/low-light', json=payload).status_code, 400)
            for mode in ('on', 'off', 'auto'):
                response = client.post('/api/low-light', json={'mode': mode})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json['low_light_mode'], mode)
                for url in ('/api/status', '/api/video/status'):
                    self.assertEqual(client.get(url).json['low_light_mode'], mode)
                page = client.get('/live').text
                self.assertIn(f'value="{mode}" selected', page)
                self.assertIn('id="video-brightness"', page)

    def test_stream_passes_enhanced_frame_to_detector_and_keeps_tracker_on_toggle(self):
        class Capture:
            def __init__(self):
                self.released = False
            def get(self, prop):
                return 30
            def read(self):
                return True, frame.copy()
            def release(self):
                self.released = True

        frame = np.full((160, 240, 3), 25, dtype=np.uint8)
        capture = Capture()
        received, sessions = [], []
        def annotate(image, tracker=None, behaviour=None, detection_recorder=None, **kwargs):
            received.append(image.copy())
            sessions.append(tracker)
            return image
        __import__('app').settings_store.update({'low_light_mode': 'on'})
        with app.test_client() as client, \
                patch('app.video_source.claim_prepared', return_value=(capture, frame.copy())), \
                patch('app.video_source.release', side_effect=lambda *args, **kwargs: capture.release()), \
                patch('app.detector.annotate', side_effect=annotate):
            response = client.get('/video_feed', buffered=False)
            self.assertEqual(response.status_code, 200)
            iterator = iter(response.response)
            self.assertTrue(next(iterator).startswith(b'--frame'))
            self.assertGreater(received[0].mean(), frame.mean())
            client.post('/api/low-light', json={'enabled': False})
            next(iterator)
            np.testing.assert_array_equal(received[-1], frame)
            self.assertIs(sessions[0], sessions[-1])
            # Auto confirmation and enhancement happen inside the same stream.
            client.post('/api/low-light', json={'mode': 'auto'})
            for _ in range(app.config['LOW_LIGHT_CONFIRM_FRAMES']):
                next(iterator)
            self.assertGreater(received[-1].mean(), frame.mean())
            self.assertEqual(client.get('/api/status').json['low_light'], 'active')
            # A processing failure must still yield a normal, encoded frame.
            with patch.object(low_light, 'enhance_low_light', side_effect=RuntimeError('test')):
                self.assertTrue(next(iterator).startswith(b'--frame'))
                np.testing.assert_array_equal(received[-1], frame)
                self.assertEqual(client.get('/api/status').json['low_light'], 'fallback')
            frame[:] = 150
            for _ in range(app.config['LOW_LIGHT_CONFIRM_FRAMES']):
                next(iterator)
            np.testing.assert_array_equal(received[-1], frame)
            self.assertEqual(client.get('/api/status').json['low_light'], 'not_required')
            self.assertTrue(all(session is sessions[0] for session in sessions))
            response.close()
            self.assertTrue(capture.released)
            self.assertIsNone(low_light.status()['scene_brightness'])


if __name__ == '__main__':
    unittest.main()
