"""Real BoT-SORT geometry tests; native appearance is checked separately."""
import unittest

import numpy as np
from ultralytics.engine.results import Results

from app import app, tracking, intrusion
from tracker import TrackingSession


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.image = np.zeros((480, 640, 3), dtype=np.uint8)
        self.session = TrackingSession(config_path=app.config['TRACKER_CONFIG_PATH'])
        self.assertIsNone(self.session.error)

    def tearDown(self):
        self.session.close()

    def update(self, rows):
        result = Results(self.image, path='', names={0:'person'},
                         boxes=np.array(rows, dtype=np.float32).reshape((-1,6)))
        return self.session.update(result)

    @staticmethod
    def ids(result):
        return [int(box.id.item()) for box in result.boxes if box.is_track]

    def test_a_continuous_motion_two_people_keep_separate_ids(self):
        baseline = None
        for frame in range(90):
            output = self.update([[40+3*frame,60,120+3*frame,300,.93,0],
                                  [500-3*frame,160,580-3*frame,400,.91,0]])
            labels = {}
            for box in output.boxes:
                self.assertTrue(box.is_track)
                person = 'upper' if float(box.xyxy[0,1]) < 100 else 'lower'
                labels[person] = int(box.id.item())
            baseline = labels if baseline is None else baseline
            self.assertEqual(labels, baseline)
            self.assertEqual(len(set(labels.values())), 2)

    def test_b_sideways_narrower_box_and_accepted_confidence_dip(self):
        for _ in range(10):
            identity = self.ids(self.update([[100,80,200,350,.94,0]]))[0]
        for width in (85,65,45,30,45,65,85,100):
            ids = self.ids(self.update([[150-width/2,80,150+width/2,350,.55,0]]))
            self.assertEqual(ids, [identity])

    def test_c_near_edge_60_missing_frames_recover_id(self):
        row = [0,100,65,350,.9,0]
        for _ in range(10):
            identity = self.ids(self.update([row]))[0]
        for _ in range(60):
            self.assertEqual(self.ids(self.update([])), [])
        for _ in range(3):
            self.assertEqual(self.ids(self.update([[1,100,66,350,.9,0]])), [identity])

    def test_d_long_absence_can_get_a_new_id(self):
        row = [0,100,65,350,.9,0]
        for _ in range(10):
            identity = self.ids(self.update([row]))[0]
        for _ in range(100): self.update([])
        for _ in range(3): output = self.update([row])
        self.assertEqual(len(self.ids(output)), 1)
        self.assertNotEqual(self.ids(output)[0], identity)

    def test_replacement_with_little_overlap_does_not_take_lost_id(self):
        for _ in range(10):
            old = self.ids(self.update([[0,100,100,350,.9,0]]))[0]
        for _ in range(2): self.update([])
        for _ in range(3): output = self.update([[80,100,180,350,.9,0]])
        self.assertEqual(len(self.ids(output)), 1)
        self.assertNotEqual(self.ids(output)[0], old)

    def test_current_configuration_and_behaviour_grace(self):
        self.assertEqual(self.session._tracker.max_frames_lost, 75)
        self.assertEqual(tracking.buffer_frames, 75)
        self.assertEqual(intrusion.lost_buffer, 75)
        self.assertEqual(intrusion.loitering_loss_grace, 2)
        self.assertEqual(__import__('app').settings_store.snapshot()['detection_confidence'], .50)
        with app.test_client() as client:
            status = client.get('/api/status').json
            self.assertEqual(status['tracker'], 'BoT-SORT')
            self.assertEqual(status['tracking_buffer_frames'], 75)
            self.assertEqual(status['tracking_match_threshold'], .85)
