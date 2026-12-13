"""Deterministic pixel-speed and behaviour integration tests; no camera claims."""
from collections import deque
import unittest
from unittest.mock import patch

import numpy as np
from ultralytics.engine.results import Results

from app import app
from behaviour_detector import IntrusionManager
from movement_detector import MovementSession


class MovementTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.events = deque(maxlen=2)
        self.movement = MovementSession(300, 3, 1, self.events, 'Test Camera', 'test', clock=lambda: self.now)

    def update(self, at, positions):
        self.now = at
        self.movement.update(positions, (480, 1280))

    def burst(self, start=0):
        for step in range(5):
            self.update(start+step*.1, {1: (100+step*40, 200)})

    def test_still_slow_normal_and_new_id_are_safe(self):
        for rate in (0, 20, 150, 300):
            self.movement.reset()
            for step in range(20):
                self.update(step*.1, {1: (100+rate*step*.1, 200)})
            self.assertFalse(self.events)
        self.update(2, {2: (1200, 20)})
        self.assertIsNone(self.movement.visible[2]['movement_speed'])
        self.assertFalse(self.movement.visible[2]['unusual'])

    def test_one_noisy_position_and_return_do_not_trigger(self):
        for step, x in enumerate((100, 100, 160, 100, 100, 100)):
            self.update(step*.1, {1: (x, 200)})
        self.assertFalse(self.events)

    def test_fast_confirmation_dedup_normal_reset_and_second_episode(self):
        self.burst()
        self.assertEqual(len(self.events), 1)
        self.assertTrue(self.movement.visible[1]['unusual'])
        event = self.events[0]
        self.assertEqual(event['movement_speed'], 400)
        for key in ('person_id','event_type','timestamp','movement_speed','camera','status','unit'):
            self.assertIn(key, event)
        self.assertEqual(event['event_type'], 'Unusual Movement')
        for step in range(5, 9):self.update(step*.1, {1: (100+step*40, 200)})
        self.assertEqual(len(self.events), 1)
        for step in range(9, 22):self.update(step*.1, {1: (420, 200)})
        self.assertFalse(self.movement.visible[1]['unusual'])
        self.assertEqual(event['status'], 'resolved')
        for step in range(1, 5):self.update(2.1+step*.1, {1: (420+step*40, 200)})
        self.assertEqual(len(self.events), 2)

    def test_independent_people_and_elapsed_time_not_frame_count(self):
        for step in range(8):
            self.update(step*.2, {1: (100+step*80, 200), 2: (800+step*10, 200)})
        self.assertTrue(self.movement.visible[1]['unusual'])
        self.assertFalse(self.movement.visible[2]['unusual'])
        self.assertAlmostEqual(self.movement.visible[1]['movement_speed'], 400)
        self.assertEqual(len(self.events), 1)

    def test_loss_tracking_gap_resize_and_reset_reseed_and_bound_memory(self):
        self.burst(); self.update(.5, {})
        self.assertFalse(self.movement.people)
        self.assertEqual(self.events[-1]['status'], 'tracking_lost')
        self.update(.6, {1:(1100,200)})
        self.assertIsNone(self.movement.visible[1]['movement_speed'])
        self.update(3, {1:(0,200)})
        self.assertIsNone(self.movement.visible[1]['movement_speed'])
        self.movement.update({1:(500,200)}, (720,1280))
        self.assertIsNone(self.movement.visible[1]['movement_speed'])
        for start in (4,5,6):
            self.movement.reset(); self.burst(start)
        self.assertEqual(len(self.events), 2)

    def test_failure_clears_unsafe_history_then_recovers(self):
        self.burst()
        with self.assertLogs('movement_detector', level='WARNING'):
            self.update(.5, {1:(float('nan'),200)})
        self.assertIsNotNone(self.movement.error)
        self.assertFalse(self.movement.people)
        self.update(.6, {1:(100,200)})
        self.assertIsNone(self.movement.error)
        self.assertFalse(self.movement.visible[1]['unusual'])


class MovementIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.manager = IntrusionManager((.7,.2,.95,.95), loitering_threshold=.3,
                                       movement_threshold=300)
        self.session = self.manager.new_session('Test Camera')
        self.now = 0
        self.session.movement.clock = self.session.loitering.clock = lambda: self.now
        self.image = np.zeros((480,1280,3), dtype=np.uint8)

    def frame(self, step, x, cls=0, tracked=True, tracking=True):
        self.now = step*.1
        row=[x,50,x+50,350,1,.9,cls] if tracked else [x,50,x+50,350,.9,cls]
        result=Results(self.image,path='',names={0:'person',2:'car'},boxes=np.array([row],dtype=np.float32))
        return self.session.annotate(self.image,result,tracking_available=tracking)

    def test_monitoring_gate_full_image_status_api_overlay_and_lifecycle(self):
        self.frame(0,0)
        self.assertFalse(self.session.movement.people)
        self.manager.start_monitoring()
        for step in range(5):output, ids=self.frame(step,100+40*step)
        self.assertFalse(ids)  # Movement is not restricted to the intrusion zone.
        self.assertEqual(self.manager.status()['movement_person_ids'],[1])
        self.assertGreater(self.session.banner_height(),0)
        self.assertTrue(output.any())
        with patch('app.intrusion',self.manager), app.test_client() as client:
            for path in ('/api/status','/api/video/status'):
                data=client.get(path).json
                self.assertEqual(data['movement_status'],'detected')
                self.assertEqual(data['movement_threshold'],300)
            self.assertEqual(len(client.get('/api/video/status').json['movement_events']),1)
            self.assertIn('movement-event-rows',client.get('/live').text)
            for path in ('/','/live','/detections','/alerts','/history','/reports','/settings','/users'):
                self.assertEqual(client.get(path).status_code,200)
        for action in (self.manager.begin_setup, self.manager.stop_monitoring, self.manager.clear_zone):
            action()
            self.assertFalse(self.session.movement.people)
            self.assertEqual(self.manager.status()['movement_status'],'stopped')

    def test_vehicles_untracked_and_unavailable_tracking_ignored(self):
        self.manager.start_monitoring()
        for kwargs in (dict(cls=2),dict(tracked=False),dict(tracking=False)):
            for step in range(5):self.frame(step,100+40*step,**kwargs)
            self.assertFalse(self.session.movement.people)
        self.assertFalse(self.manager.movement_events)

    def test_real_yolo_botsort_movement_labels_and_other_rules(self):
        import cv2
        from ultralytics.utils import ASSETS
        from app import detector
        from tracker import TrackingSession
        manager=IntrusionManager((0,0,1,1),loitering_threshold=.3,movement_threshold=10)
        session=manager.new_session('YOLO fixture')
        session.movement.clock=session.loitering.clock=lambda:self.now
        manager.start_monitoring()
        image=cv2.resize(cv2.imread(str(ASSETS/'bus.jpg')),(608,800))
        tracker=TrackingSession()
        original=cv2.putText
        try:
            with patch('cv2.putText',wraps=original) as draw:
                for step in range(8):
                    self.now=step*.1
                    frame=cv2.warpAffine(image,np.float32([[1,0,step*3],[0,1,0]]),(608,800))
                    output=detector.annotate(frame,tracker=tracker,behaviour=session)
            texts=[call.args[1] for call in draw.call_args_list]
            self.assertTrue(any('UNUSUAL MOVEMENT DETECTED' in text for text in texts))
            self.assertTrue(any('ID ' in text and '%' in text and 'FAST' in text for text in texts))
            self.assertTrue(manager.events)
            self.assertTrue(manager.loitering_events)
            self.assertTrue(manager.movement_events)
            self.assertIsNone(tracker.error)
            self.assertTrue(tracker.reid_seen)
            self.assertEqual(output.shape,image.shape)
        finally:
            manager.close_session(session)
            tracker.close()

    def test_movement_failure_preserves_intrusion_loitering_and_recovers(self):
        self.manager.start_monitoring()
        with patch.object(self.session.movement,'_update',side_effect=RuntimeError('test')):
            with self.assertLogs('movement_detector',level='WARNING'):
                for step in range(5):output, ids=self.frame(step,1000)
        self.assertEqual(ids,{1})
        self.assertEqual(self.manager.status()['loitering_status'],'detected')
        self.assertEqual(self.manager.status()['movement_status'],'unavailable')
        self.frame(5,1000)
        self.assertEqual(self.manager.status()['movement_status'],'normal')


if __name__ == '__main__':
    unittest.main()
