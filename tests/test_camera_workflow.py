"""Manual-only regression checks. Hardware/probe processes and timers are mocked."""

import subprocess
import unittest
from unittest.mock import MagicMock, Mock, patch

import numpy as np

from camera_discovery import discover_cameras, run_probe
from video_source import VideoSource, VideoUnavailable


class CameraWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.capture = Mock()
        self.capture.get.return_value = 30
        self.frame = np.zeros((120, 160, 3), dtype=np.uint8)

    def test_probe_timeout_does_not_prevent_later_indices(self):
        results = [subprocess.TimeoutExpired('probe', 2),
                   subprocess.CompletedProcess([], 0, '{"usable":true}\n', ''),
                   subprocess.CompletedProcess([], 0, '{"usable":false}\n', '')]
        with patch('camera_discovery.run_probe', side_effect=results) as run:
            cameras, warnings = discover_cameras(3, 2)
        self.assertEqual(cameras, [dict(index=1, label='Camera 1')])
        self.assertEqual(len(warnings), 1)
        self.assertEqual([call.args[0] for call in run.call_args_list], [0, 1, 2])
        self.assertTrue(all(call.args[1] == 2 for call in run.call_args_list))

    def test_unselected_source_never_opens_hardware(self):
        source = VideoSource(None, require_selection=True)
        with patch('video_source.open_video') as opening:
            with self.assertRaisesRegex(VideoUnavailable, 'select a camera'):
                source.open()
            opening.assert_not_called()
        self.assertIsNone(source.info()['active_camera_index'])

    def test_hung_probe_is_killed_and_reaped(self):
        context = MagicMock()
        worker = context.__enter__.return_value
        worker.communicate.side_effect = [subprocess.TimeoutExpired('probe', 2), ('', '')]
        with patch('camera_discovery.subprocess.Popen', return_value=context):
            with self.assertRaises(subprocess.TimeoutExpired):
                run_probe(1, 2)
        worker.kill.assert_called_once()
        self.assertEqual(worker.communicate.call_count, 2)

    def test_start_and_stream_use_one_capture_and_stale_feed_cannot_claim_it(self):
        source = VideoSource(None, require_selection=True)
        with patch('video_source.open_video', return_value=(self.capture, self.frame)) as opening, \
             patch('video_source.Timer') as timer:
            status = source.start_camera(0)
            self.assertEqual(status['camera_index'], 0)
            self.assertTrue(status['preview_pending'])
            with self.assertRaises(VideoUnavailable):
                source.claim_prepared(status['source_revision'] - 1)
            capture, frame = source.claim_prepared(status['source_revision'])
            self.assertIs(capture, self.capture)
            self.assertIs(frame, self.frame)
            opening.assert_called_once_with(0)
            timer.return_value.cancel.assert_called_once()
            with self.assertRaises(VideoUnavailable):
                source.claim_prepared(status['source_revision'])
            self.assertFalse(source.request_stop(timeout=0))
            source.release(capture)
        self.assertIsNone(source.info()['active_camera_index'])

    def test_stop_releases_unclaimed_capture_and_allows_another_camera(self):
        source = VideoSource(None, require_selection=True)
        with patch('video_source.open_video', return_value=(self.capture, self.frame)), \
             patch('video_source.Timer'):
            source.start_camera(1)
            self.assertTrue(source.request_stop(timeout=0))
            self.capture.release.assert_called_once()
            self.assertIsNone(source.info()['active_camera_index'])
            self.assertTrue(source.select_camera(0))

    def test_unclaimed_preview_expires_without_processing(self):
        source = VideoSource(None, require_selection=True)
        with patch('video_source.open_video', return_value=(self.capture, self.frame)), \
             patch('video_source.Timer'):
            status = source.start_camera(1)
            source._expire_preview(self.capture)
            self.capture.release.assert_called_once()
            with self.assertRaises(VideoUnavailable):
                source.claim_prepared(status['source_revision'])

    def test_discovery_and_streaming_are_mutually_exclusive(self):
        source = VideoSource(None, require_selection=True)
        with patch('video_source.discover_cameras', return_value=([dict(index=0, label='Camera 0')], [])) as discover:
            self.assertEqual(len(source.discover()), 1)
            discover.assert_called_once()
        with patch('video_source.open_video', return_value=(self.capture, self.frame)), \
             patch('video_source.Timer'), patch('video_source.discover_cameras') as discover:
            source.start_camera(0)
            with self.assertRaises(VideoUnavailable):
                source.discover()
            discover.assert_not_called()
            source.request_stop(timeout=0)


if __name__ == '__main__':
    unittest.main()
