"""Manual-only mocked checks: never open a physical camera or import Flask app."""

import unittest
from unittest.mock import Mock, patch

import numpy as np

from video_source import VideoSource, VideoUnavailable, is_file_source, open_video, source_name


class UsbCameraTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.zeros((480, 640, 3), dtype=np.uint8)
        self.capture = Mock()
        self.capture.isOpened.return_value = True
        self.capture.read.return_value = (True, self.frame)
        self.capture.get.return_value = 30

    def test_configuration_and_status_never_open_camera(self):
        with patch('video_source.cv2.VideoCapture') as open_capture:
            source = VideoSource(2, label='USB Webcam')
            for _ in range(3):
                status = source.info()
                self.assertEqual(status['source'], 'USB Webcam')
                self.assertEqual(status['camera_index'], 2)
                self.assertEqual(status['camera'], 'waiting')
            open_capture.assert_not_called()

    def test_usb_can_be_index_zero_and_numeric_index_is_passed_unchanged(self):
        with patch('video_source.cv2.VideoCapture', return_value=self.capture) as open_capture:
            source = VideoSource(0, label='USB Webcam')
            capture, frame = source.open()
            open_capture.assert_called_once_with(0)
            self.assertIs(frame, self.frame)
            self.assertEqual(source.info()['source'], 'USB Webcam')
            self.assertEqual(source.info()['camera'], 'connected')
            source.release(capture)
            self.assertFalse(source._captures)
            self.assertEqual(source.info()['camera'], 'waiting')
            self.capture.release.assert_called()

    def test_failed_open_releases_device_and_keeps_readable_source_error(self):
        self.capture.isOpened.return_value = False
        with patch('video_source.cv2.VideoCapture', return_value=self.capture):
            source = VideoSource(3, label='USB Webcam')
            with self.assertRaisesRegex(VideoUnavailable, 'USB Webcam Not Available.*device 3'):
                source.open()
        self.capture.release.assert_called_once()
        self.assertEqual(source.info()['camera'], 'not_connected')
        self.assertIn('selected camera', source.info()['message'])
        self.assertFalse(source._captures)

    def test_probe_and_normal_shutdown_release_and_reject_reopening(self):
        with patch('video_source.cv2.VideoCapture', return_value=self.capture):
            source = VideoSource(1, label='USB Webcam')
            status = source.probe()
            self.assertEqual(status['camera_index'], 1)
            self.assertFalse(source._captures)
            self.capture.release.assert_called()
            source.open()
            with self.assertRaisesRegex(VideoUnavailable, 'already streaming'):
                source.open()
            source.close_all()
            self.assertFalse(source._captures)
            with self.assertRaisesRegex(VideoUnavailable, 'shutting down'):
                source.open()

    def test_sample_file_loop_classification_does_not_use_usb_label(self):
        source = VideoSource('static/videos/sample.mp4', label='USB Webcam')
        self.assertEqual(source.info()['source'], 'Sample Video')
        self.assertIsNone(source.info()['camera_index'])
        self.assertTrue(is_file_source(source.source))
        self.assertFalse(is_file_source(0))
        self.assertEqual(source_name(0), 'Camera 0')

    def test_read_failure_releases_the_capture(self):
        self.capture.read.return_value = (False, None)
        with patch('video_source.cv2.VideoCapture', return_value=self.capture):
            with self.assertRaises(VideoUnavailable):
                open_video(1)
        self.capture.release.assert_called_once()


if __name__ == '__main__':
    unittest.main()
