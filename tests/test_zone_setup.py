"""Zone setup and monitoring must be explicit, independent of video/tracking."""
import unittest
from unittest.mock import patch

import numpy as np
from ultralytics.engine.results import Results

from app import app, intrusion
from behaviour_detector import IntrusionManager


class ZoneSetupTests(unittest.TestCase):
    def setUp(self):
        self.manager = IntrusionManager()
        self.session = self.manager.new_session('Preview Camera')
        self.image = np.zeros((200, 400, 3), dtype=np.uint8)
        self.result = Results(self.image, path='', names={0: 'person'},
                              boxes=np.array([[250, 40, 310, 160, 8, .9, 0]], dtype=np.float32))

    def frame(self):
        return self.session.annotate(self.image, self.result)

    def test_preview_setup_saved_ready_explicit_start_pause_and_clear(self):
        initial = self.manager.status()
        self.assertEqual(initial['behaviour_monitoring'], 'stopped')
        self.assertEqual(initial['restricted_zone'], 'not_set')
        self.assertIs(self.frame()[0], self.image)
        self.assertEqual(len(self.manager.events), 0)
        with self.assertRaisesRegex(ValueError, 'set a restricted zone first'):
            self.manager.start_monitoring()
        self.manager.begin_setup()
        self.frame()
        self.manager.save_zone([.5, .2, .9, .9])
        self.assertEqual(self.manager.status()['restricted_zone'], 'ready')
        self.assertFalse(self.manager.monitoring_enabled)
        ready_frame, ids = self.frame()
        self.assertFalse(np.array_equal(ready_frame, self.image))
        self.assertEqual(ids, set())
        self.assertEqual(len(self.manager.events), 0)
        self.manager.start_monitoring()
        self.frame(); self.frame()
        self.assertEqual(len(self.manager.events), 1)
        self.assertEqual(self.manager.status()['intrusion_person_ids'], [8])
        self.manager.begin_setup()
        for _ in range(3): self.frame()
        self.assertEqual(len(self.manager.events), 1)
        self.assertEqual(self.manager.events[0]['status'], 'paused')
        with self.assertRaisesRegex(ValueError, 'Save'):
            self.manager.start_monitoring()
        self.manager.save_zone([.0, .0, .2, .9])  # This new zone excludes the person.
        self.manager.start_monitoring()
        self.frame()
        self.assertEqual(self.manager.status()['intrusion_status'], 'normal')
        self.manager.clear_zone()
        self.frame()
        self.assertEqual(self.manager.status()['restricted_zone'], 'not_set')
        self.assertEqual(self.manager.status()['behaviour_monitoring'], 'stopped')
        self.assertEqual(len(self.manager.events), 1)

    def test_zone_validation_rejects_invalid_inputs_without_mutation(self):
        self.manager.save_zone([.1, .1, .8, .8])
        for zone in (None, [], {}, 'abcd', [0, 0, 1], [0, 0, 0, 1], [-1, 0, 1, 1],
                     [0, 0, 1.01, 1], [0, 0, float('nan'), 1], [False, 0, 1, 1], [0, .9, 1, .1]):
            with self.assertRaises(ValueError): self.manager.save_zone(zone)
            self.assertEqual(self.manager.zone, (.1, .1, .8, .8))

    def test_normalized_zone_maps_to_processed_frame_pixels(self):
        self.manager.save_zone([.25, .25, .75, .75])
        with patch('behaviour_detector.cv2.rectangle') as draw:
            self.frame()
            self.assertEqual(draw.call_args.args[1:3], ((100, 50), (300, 150)))

    def test_close_retains_zone_but_stops_monitoring_and_new_preview_is_stopped(self):
        self.manager.save_zone([.5, .2, .9, .9])
        self.manager.start_monitoring()
        self.frame()
        self.manager.close_session(self.session)
        self.assertEqual(self.manager.status()['restricted_zone'], 'ready')
        self.assertEqual(self.manager.status()['behaviour_monitoring'], 'stopped')
        self.session = self.manager.new_session('New Preview')
        self.frame()
        self.assertEqual(len(self.manager.events), 1)

    def test_api_gates_and_refresh_and_no_tracking_reset(self):
        with patch('app.intrusion', self.manager), patch('tracker.TrackingSession.reset') as tracker_reset, app.test_client() as client:
            self.assertEqual(client.post('/api/monitoring/start').status_code, 409)
            self.assertEqual(client.post('/api/zone/setup').status_code, 200)
            for payload in ({}, {'zone': []}, {'zone': [0, 0, 2, 1]}, {'zone': 'bad'}):
                self.assertEqual(client.post('/api/zone', json=payload).status_code, 400)
            saved = client.post('/api/zone', json={'zone': [.5, .2, .9, .9]})
            self.assertEqual(saved.status_code, 200)
            self.assertEqual(saved.json['restricted_zone_coordinates'], [.5, .2, .9, .9])
            self.assertEqual(saved.json['restricted_zone'], 'ready')
            self.assertIn('>Ready</dd>', client.get('/live').text)
            self.assertEqual(client.post('/api/monitoring/start').status_code, 200)
            self.frame()
            self.assertEqual(client.get('/api/status').json['intrusion_status'], 'intrusion_detected')
            self.assertEqual(client.post('/api/monitoring/stop').json['behaviour_monitoring'], 'stopped')
            self.assertEqual(client.delete('/api/zone').json['restricted_zone'], 'not_set')
            self.assertEqual(client.get('/api/video/status').json['restricted_zone_coordinates'], None)
            tracker_reset.assert_not_called()
