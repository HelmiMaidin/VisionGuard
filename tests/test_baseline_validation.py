"""Manual-only regression checks with synthetic boxes/captures; never open a camera."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from behaviour_detector import IntrusionManager
from detection_utils import detection_values, tracking_id
from evidence_frames import EvidenceFrameBuffer
from tracker import TrackingManager
from video_source import VideoSource, VideoUnavailable, generate_frames, open_video


def box(identity=7):
    return SimpleNamespace(cls=np.array(0), conf=np.array(.9), id=np.array(identity),
                           is_track=True, xyxy=np.array([[10, 10, 40, 50]]))


class BaselineValidationTests(unittest.TestCase):
    def test_bad_ids_do_not_replace_or_round_identities(self):
        for identity in (float('nan'), float('inf'), -.5, 1.5, True, -1, 2**63):
            with self.subTest(identity=identity):
                self.assertIsNone(tracking_id(box(identity)))
        self.assertEqual(tracking_id(box(2**63 - 1)), 2**63 - 1)
        self.assertEqual(tracking_id(box(7)), 7)
        malformed = box()
        malformed.xyxy = np.array([[float('nan'), 10, 40, 50]])
        self.assertIsNone(detection_values(malformed))

    def test_invalid_person_does_not_erase_valid_evidence_observation(self):
        buffer = EvidenceFrameBuffer()
        image = np.zeros((60, 80, 3), dtype=np.uint8)
        result = SimpleNamespace(orig_shape=(60, 80), boxes=[box(float('nan')), box(7)])
        buffer.remember(image, result, revision=1)
        self.assertEqual(set(buffer.frames[-1]['people']), {7})

    def test_extreme_zone_coordinates_are_validation_errors(self):
        for zone in ([0, 0, 10**400, 1], [0, 0, float('nan'), 1], [False, 0, 1, 1]):
            with self.assertRaises(ValueError):
                IntrusionManager.validate_zone(zone)
        self.assertEqual(IntrusionManager.validate_zone([0, 0, 1, 1]), (0., 0., 1., 1.))

    def test_owned_capture_is_released_once_after_generator_closes(self):
        image = np.zeros((60, 80, 3), dtype=np.uint8)
        capture = Mock()
        capture.isOpened.return_value = True
        capture.read.return_value = (True, image)
        capture.get.return_value = 30
        source = VideoSource(1)
        with patch('video_source.cv2.VideoCapture', return_value=capture):
            owned, first = source.open()
            frames = generate_frames(owned, first, loop=False, release_on_close=False)
            next(frames)
            frames.close()
            capture.release.assert_not_called()
            source.release(owned)
            source.release(owned)
        capture.release.assert_called_once()
        self.assertFalse(source.info()['stream_open'])

    def test_empty_initial_frame_releases_failed_capture(self):
        capture = Mock()
        capture.isOpened.return_value = True
        capture.read.return_value = (True, np.zeros((0, 0, 3), dtype=np.uint8))
        with patch('video_source.cv2.VideoCapture', return_value=capture):
            with self.assertRaises(VideoUnavailable):
                open_video(1)
        capture.release.assert_called_once()

    def test_unreadable_tracker_configuration_keeps_status_available(self):
        with patch('tracker.load_config', side_effect=ValueError('Invalid YAML')):
            manager = TrackingManager()
        self.assertEqual(manager.status()['tracking'], 'error')
        self.assertIn('Invalid YAML', manager.status()['tracking_message'])


if __name__ == '__main__':
    unittest.main()
