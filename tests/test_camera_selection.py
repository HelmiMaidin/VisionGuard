"""Manual-only camera-selection checks. All VideoCapture calls are mocked."""

import unittest
from unittest.mock import Mock, patch

import numpy as np

from video_source import VideoSource, VideoUnavailable, generate_frames
from camera_discovery import probe_camera


class CameraSelectionTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.zeros((120, 160, 3), dtype=np.uint8)

    def capture(self, opened=True):
        capture = Mock()
        capture.isOpened.return_value = opened
        capture.read.return_value = (True, self.frame.copy())
        capture.get.return_value = 30
        return capture

    def test_reading_status_does_not_probe_and_start_requires_selection(self):
        with patch('video_source.cv2.VideoCapture') as factory:
            source = VideoSource(1, require_selection=True)
            self.assertFalse(source.info()['camera_selected'])
            with self.assertRaisesRegex(VideoUnavailable, 'select a camera first'):
                source.open()
            factory.assert_not_called()

    def test_discovery_delegates_to_bounded_probes_without_selecting(self):
        expected = [{'index': 0, 'label': 'Camera 0'}, {'index': 1, 'label': 'Camera 1'}]
        with patch('video_source.discover_cameras', return_value=(expected, [])) as probing:
            source = VideoSource(None, require_selection=True)
            self.assertEqual(source.discover(), expected)
            self.assertEqual(probing.call_args.args[0], 5)
        self.assertFalse(source._captures)
        self.assertFalse(source.info()['camera_selected'])

    def test_probe_releases_each_device_before_the_next(self):
        captures = []
        def factory(index):
            if captures:
                captures[-1].release.assert_called_once()
            capture = self.capture(opened=index in (0, 1))
            captures.append(capture)
            return capture
        with patch('cv2.VideoCapture', side_effect=factory):
            usable = [index for index in range(5) if probe_camera(index)['usable']]
        self.assertEqual(usable, [0, 1])
        for capture in captures:
            capture.release.assert_called_once()

    def test_no_frames_excludes_opened_device_and_releases_it(self):
        capture = self.capture()
        capture.read.return_value = (False, None)
        with patch('cv2.VideoCapture', return_value=capture):
            self.assertFalse(probe_camera(0)['usable'])
        capture.release.assert_called_once()

    def test_switch_is_blocked_until_generator_and_owner_cleanup_finish(self):
        first, second = self.capture(), self.capture()
        with patch('video_source.cv2.VideoCapture', side_effect=[first, second]) as factory:
            source = VideoSource(1, require_selection=True)
            source.select_camera(0)
            old_revision = source.info()['source_revision']
            capture, frame = source.open(expected_revision=old_revision)
            frames = generate_frames(capture, frame, loop=False, should_stop=source.stop_requested,
                                     release_on_close=False)
            self.assertTrue(next(frames).startswith(b'--frame'))
            with self.assertRaises(VideoUnavailable):
                source.discover()
            with self.assertRaises(VideoUnavailable):
                source.select_camera(1)
            self.assertFalse(source.request_stop(timeout=0))
            with self.assertRaises(StopIteration):
                next(frames)
            # Flask owns both hardware release and its capture registry.
            with self.assertRaises(VideoUnavailable):
                source.select_camera(1)
            source.release(capture)
            self.assertTrue(source.request_stop(timeout=0))
            self.assertTrue(source.select_camera(1))
            with self.assertRaisesRegex(VideoUnavailable, 'Camera stream changed'):
                source.open(expected_revision=old_revision)
            capture, _ = source.open(expected_revision=source.info()['source_revision'])
            self.assertEqual(source.info()['source'], 'Camera 1')
            source.release(capture)
            self.assertEqual([call.args[0] for call in factory.call_args_list], [0, 1])

    def test_invalid_indices_and_excessive_discovery_are_rejected_without_open(self):
        source = VideoSource(1, require_selection=True)
        with patch('video_source.cv2.VideoCapture') as factory:
            for value in (None, True, -1, 5, '1', 1.5):
                with self.assertRaises(ValueError):
                    source.select_camera(value)
            for limit in (0, 6, True):
                with self.assertRaises(ValueError):
                    source.discover(limit)
            factory.assert_not_called()

    def test_probe_returns_selection_version_and_unknown_fps_is_safe(self):
        capture = self.capture()
        capture.get.return_value = None
        with patch('video_source.cv2.VideoCapture', return_value=capture):
            source = VideoSource(1, require_selection=True)
            source.select_camera(1)
            info = source.probe()
        self.assertEqual(info['camera_index'], 1)
        self.assertEqual(info['source_revision'], source.info()['source_revision'])
        self.assertIsNone(info['fps'])
        self.assertFalse(source._captures)
        capture.release.assert_called_once()

    def test_file_source_does_not_require_numeric_camera_selection(self):
        source = VideoSource('static/videos/sample.mp4', require_selection=True)
        self.assertTrue(source.info()['camera_selected'])
        self.assertEqual(source.info()['source'], 'Sample Video')


if __name__ == '__main__':
    unittest.main()
