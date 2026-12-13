"""Real BoT-SORT plus controlled appearance vectors and actual YOLO features.

Synthetic vectors test association logic, not accuracy on real people.
"""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from ultralytics.engine.results import Results
from ultralytics.trackers.bot_sort import BOTSORT
from ultralytics.utils import ASSETS

from app import detector, tracking
from tracker import TrackingSession, load_config


class ReIDTests(unittest.TestCase):
    def setUp(self):
        self.image = np.zeros((480,640,3), dtype=np.uint8)
        self.session = TrackingSession()
        self.a = np.eye(64, dtype=np.float32)[0]
        self.b = np.eye(64, dtype=np.float32)[1]

    def tearDown(self):
        self.session.close()

    def update(self, boxes, features):
        result = Results(self.image, path='', names={0:'person'},
                         boxes=np.array(boxes,dtype=np.float32).reshape((-1,6)))
        return self.session.update(result,features=np.array(features,dtype=np.float32).reshape((-1,64)))

    @staticmethod
    def ids(result):
        return [int(box.id.item()) for box in result.boxes if box.is_track]

    def test_a_b_c_d_stationary_pose_motion_partial_occlusion(self):
        for _ in range(8):
            identity = self.ids(self.update([[100,100,200,350,.9,0]],[self.a]))[0]
        for width in (90,70,50,45,70,100):
            self.assertEqual(self.ids(self.update([[150-width/2,100,150+width/2,350,.55,0]],[self.a])),[identity])
        for x in list(range(100,121,2))+list(range(120,99,-2)):
            self.assertEqual(self.ids(self.update([[x,100,x+100,350,.9,0]],[self.a])),[identity])
        for top in (120,150,170,140,100):
            self.assertEqual(self.ids(self.update([[100,top,200,350,.8,0]],[self.a])),[identity])
        self.assertTrue(self.session.reid_seen)

    def test_e_f_edge_loss_recovery_then_long_loss_new_id(self):
        for _ in range(10):
            identity=self.ids(self.update([[0,100,65,350,.9,0]],[self.a]))[0]
        for _ in range(20):self.update([],[])
        self.assertEqual(self.ids(self.update([[1,100,66,350,.9,0]],[self.a])),[identity])
        for _ in range(100):self.update([],[])
        for _ in range(3):out=self.update([[1,100,66,350,.9,0]],[self.a])
        self.assertNotEqual(self.ids(out),[identity])

    def test_g_h_two_people_ambiguous_crossing_reid_reduces_swaps(self):
        results={}
        for reid in (False,True):
            cfg=load_config();cfg['with_reid']=reid
            tracker=BOTSORT(SimpleNamespace(**cfg))
            before=np.array([[100,100,200,350,.9,0],[125,100,225,350,.9,0]],dtype=np.float32)
            after=np.array([[120,100,220,350,.9,0],[105,100,205,350,.9,0]],dtype=np.float32)
            for _ in range(10):
                tracker.update(Results(self.image,path='',names={0:'person'},boxes=before).boxes.numpy(),self.image,feats=np.stack([self.a,self.b]))
            rows=tracker.update(Results(self.image,path='',names={0:'person'},boxes=after).boxes.numpy(),self.image,feats=np.stack([self.a,self.b]))
            mapping={int(row[-1]):int(row[4]) for row in rows}
            results[reid]=mapping
        self.assertEqual(results[True],{0:1,1:2})
        self.assertNotEqual(results[False],results[True])

    def test_real_yolo_features_model_tracker_hook_and_sessions_persist(self):
        image=cv2.resize(cv2.imread(str(ASSETS/'bus.jpg')),(608,800))
        first_model=first_predictor=first_hook=None
        tracker_object=self.session._tracker
        ids=[]
        for index in range(5):
            frame=cv2.warpAffine(image,np.float32([[1,0,index],[0,1,0]]),(608,800))
            detector.annotate(frame,tracker=self.session)
            self.assertIsNone(self.session.error)
            self.assertTrue(self.session.reid_seen,self.session.reid_message)
            self.assertGreater(self.session.reid_feature_count,0)
            self.assertTrue(all(track.curr_feat is not None and track.curr_feat.shape==(64,) for track in tracker_object.tracked_stracks))
            first_model=detector._model if first_model is None else first_model
            first_predictor=detector._model.predictor if first_predictor is None else first_predictor
            first_hook=detector._feature_hook if first_hook is None else first_hook
            self.assertIs(detector._model,first_model)
            self.assertIs(detector._model.predictor,first_predictor)
            self.assertIs(detector._feature_hook,first_hook)
            self.assertIs(self.session._tracker,tracker_object)
            ids.append({track.track_id for track in tracker_object.tracked_stracks})
        self.assertGreaterEqual(len(set.intersection(*ids)),3)
        # A second stream cannot reset/reissue IDs in the first stream.
        other=TrackingSession()
        try:
            detector.annotate(image.copy(),tracker=other)
            previous_frame=tracker_object.frame_id
            detector.annotate(image.copy(),tracker=self.session)
            self.assertEqual(tracker_object.frame_id,previous_frame+1)
            self.assertIsNot(other._tracker,tracker_object)
        finally:other.close()
        self.assertIsNone(detector._model.predictor._feats)

    def test_feature_alignment_after_class_confidence_filter(self):
        from yolo_detector import YoloDetector
        local=YoloDetector('models/yolov8n.pt',.5)
        local.prepare()
        result=Results(self.image,path='',names={0:'person',2:'car',56:'chair'},
                       boxes=np.array([[10,10,50,200,.9,0],[100,10,150,200,.49,0],[200,10,250,200,.95,56],[300,10,380,200,.8,2]],dtype=np.float32))
        import torch
        result.feats=torch.arange(4*64,dtype=torch.float32).reshape(4,64)
        with patch.object(local._model,'predict',return_value=[result]),patch.object(self.session,'update',wraps=self.session.update) as update:
            local.annotate(self.image.copy(),tracker=self.session)
            supplied=update.call_args.kwargs['features']
            np.testing.assert_array_equal(supplied,result.feats.numpy()[[0,3]])
            self.assertEqual(len(update.call_args.args[0].boxes),2)

    def test_reid_status_and_tracker_failure_fallback(self):
        manager_session=tracking.new_session()
        try:
            detector.annotate(cv2.imread(str(ASSETS/'bus.jpg')),tracker=manager_session)
            status=tracking.status()
            self.assertEqual(status['tracker'],'BoT-SORT')
            self.assertTrue(status['reid_enabled'])
            self.assertEqual(status['reid'],'active')
            self.assertGreater(status['reid_features'],0)
        finally:tracking.close_session(manager_session)
        with patch('tracker.find_spec',return_value=None):
            failed=TrackingSession()
            self.assertIn('pip install',failed.error)
            plain=Results(self.image,path='',names={0:'person'},boxes=np.array([[10,10,100,200,.9,0]],dtype=np.float32))
            self.assertIs(failed.update(plain),plain)
