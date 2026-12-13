"""Manual-only synthetic evidence checks; no app, cameras, weights or commands.

The agent does not execute this suite. All capture objects below are fake.
"""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from evidence_frames import EvidenceFrameBuffer
from performance_config import EVIDENCE_BUFFER_FRAMES, EVIDENCE_JPEG_QUALITY
from video_source import generate_frames


class EvidenceFrameTests(unittest.TestCase):
    def setUp(self):
        self.buffer = EvidenceFrameBuffer()
        self.now = 10.0
        self.clock = patch('evidence_frames.monotonic', side_effect=lambda: self.now)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        # Deterministic texture in the subject, no random generator or external image.
        grid = ((np.indices((200, 400)).sum(axis=0) // 4) % 2 * 255).astype(np.uint8)
        self.sharp = np.repeat(grid[:, :, None], 3, axis=2)
        self.blurred = cv2.GaussianBlur(self.sharp, (15, 15), 4)
        self.event = dict(event_type='Intrusion', person_id=7)
        self.zone = (.5, .2, .9, .9)

    @staticmethod
    def result(x=280, identity=7):
        boxes = [] if identity is None else [SimpleNamespace(
            cls=np.array(0), id=np.array(identity), is_track=True, conf=np.array(.9),
            xyxy=np.array([[x-20, 40, x+20, 150]]))]
        return SimpleNamespace(orig_shape=(200, 400), boxes=boxes)

    def remember(self, image, result=None, revision=1):
        self.now += .1
        self.buffer.remember(image, result if result is not None else self.result(), revision)

    def test_prefers_sharper_subject_before_overlays(self):
        self.remember(self.sharp)
        self.remember(self.blurred)
        selected = self.buffer.select(self.event, self.zone)
        np.testing.assert_array_equal(selected, self.sharp)
        self.assertFalse(np.shares_memory(selected, self.buffer.frames[0]['frame']))

    def test_missing_person_and_outside_zone_break_previous_visit(self):
        self.remember(self.sharp)
        self.remember(self.sharp, self.result(identity=None))
        self.assertIsNone(self.buffer.select(self.event, self.zone))
        self.remember(self.blurred)
        np.testing.assert_array_equal(self.buffer.select(self.event, self.zone), self.blurred)
        self.buffer.clear()
        self.remember(self.sharp, self.result(x=80))
        self.remember(self.blurred)
        np.testing.assert_array_equal(self.buffer.select(self.event, self.zone), self.blurred)

    def test_bounded_copies_stale_frames_context_and_scoring_failure(self):
        for _ in range(8):
            self.remember(self.sharp)
        self.assertEqual(len(self.buffer.frames), EVIDENCE_BUFFER_FRAMES)
        self.assertFalse(np.shares_memory(self.buffer.frames[-1]['frame'], self.sharp))
        self.remember(self.blurred, revision=2)
        self.assertEqual(len(self.buffer.frames), 1)
        with patch('evidence_frames.cv2.Laplacian', side_effect=cv2.error('Scoring failure')):
            self.assertIsNone(self.buffer.select(self.event, self.zone))
        self.now += 1
        self.assertIsNone(self.buffer.select(self.event, self.zone))

    def test_source_frame_reaches_processor_before_preview_resize(self):
        native = np.zeros((1080, 1920, 3), dtype=np.uint8)
        capture = Mock()
        capture.get.return_value = 30
        observed = []

        def process(preview, original):
            observed.append((preview.shape, original.shape))
            return preview

        frames = generate_frames(capture, native, processor=process, include_source_frame=True)
        try:
            next(frames)
        finally:
            frames.close()
        self.assertEqual(observed, [((540, 960, 3), native.shape)])
        capture.release.assert_called_once()
        capture.read.assert_not_called()
        self.assertEqual(EVIDENCE_JPEG_QUALITY, 93)


if __name__ == '__main__':
    unittest.main()
