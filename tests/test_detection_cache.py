"""Manual-only regression tests: real Results containers, fake model predictions.

No camera, model weights, Flask app or database is opened by these tests.
"""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np
import torch
from ultralytics.engine.results import Results

from yolo_detector import YoloDetector


class DetectionCacheTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.zeros((120, 160, 3), dtype=np.uint8)
        self.result = Results(
            self.frame, path='', names={0: 'person'},
            boxes=torch.tensor([[20, 35, 70, 100, .9, 0]], dtype=torch.float32),
        )
        self.detector = YoloDetector('unused-test-model.pt', confidence=.5)
        self.detector._model = SimpleNamespace(
            predict=Mock(return_value=[self.result]), predictor=SimpleNamespace(_feats=None),
        )

    def test_tracker_numpy_boxes_keep_id_confidence_and_skipped_frame(self):
        tracked = Results(
            self.frame, path='', names={0: 'person'},
            boxes=np.array([[20, 35, 70, 100, 7, .9, 0]], dtype=np.float32),
        )
        tracker = SimpleNamespace(started=True, error=None, requires_reid=False,
                                  update=Mock(return_value=tracked))
        recorder = SimpleNamespace(record=Mock())
        state = {}
        with patch('yolo_detector.monotonic', return_value=100), \
             patch('yolo_detector.AI_FRAME_SKIP', 2), \
             patch('yolo_detector.cv2.putText', wraps=cv2.putText) as put_text:
            first = self.detector.annotate(self.frame.copy(), tracker=tracker,
                                           detection_recorder=recorder, frame_state=state)
            self.assertIsInstance(state['boxes'], np.ndarray)
            self.assertFalse(np.shares_memory(state['boxes'], tracked.boxes.data))
            tracked.boxes.data[0, 4] = 99  # Later tracker changes must not alter the cache.
            second = self.detector.annotate(self.frame.copy(), tracker=tracker,
                                            detection_recorder=recorder, frame_state=state)
        self.detector._model.predict.assert_called_once()
        tracker.update.assert_called_once()
        recorder.record.assert_called_once()  # Reused boxes must not produce fresh records.
        labels = [call.args[1] for call in put_text.call_args_list]
        self.assertEqual(labels, ['Person ID 7 - 90%', 'Person ID 7 - 90%'])
        self.assertTrue(np.any(first))
        self.assertTrue(np.any(second))

    def test_tensor_detection_boxes_also_support_frame_reuse(self):
        state = {}
        with patch('yolo_detector.monotonic', return_value=100), \
             patch('yolo_detector.AI_FRAME_SKIP', 2):
            self.detector.annotate(self.frame.copy(), frame_state=state)
            output = self.detector.annotate(self.frame.copy(), frame_state=state)
        self.detector._model.predict.assert_called_once()
        np.testing.assert_allclose(state['boxes'], self.result.boxes.data.numpy())
        self.assertTrue(np.any(output))
        self.assertIsNone(self.detector.status()['ai_message'])

    def test_saved_confidence_change_refreshes_cached_boxes(self):
        values = {'detection_confidence': .5}
        self.detector.settings_provider = lambda: values.copy()
        state = {}
        with patch('yolo_detector.monotonic', return_value=100), \
             patch('yolo_detector.AI_FRAME_SKIP', 2):
            self.detector.annotate(self.frame.copy(), frame_state=state)
            values['detection_confidence'] = .95
            output = self.detector.annotate(self.frame.copy(), frame_state=state)
        self.assertEqual(self.detector._model.predict.call_count, 2)
        self.assertEqual(self.detector._model.predict.call_args.kwargs['conf'], .95)
        self.assertEqual(len(state['boxes']), 0)
        self.assertFalse(np.any(output))


if __name__ == '__main__':
    unittest.main()
