"""Configurable OpenCV input: local camera now, sample files when selected."""

import logging
import math
from pathlib import Path
from threading import Condition, Event, RLock, Timer
import time

import cv2
from camera_config import CAMERA_SCAN_LIMIT, CAMERA_PROBE_TIMEOUT, CAMERA_PREVIEW_TIMEOUT
from camera_discovery import discover_cameras
from performance_config import (CAMERA_WIDTH, CAMERA_HEIGHT, PROCESSING_WIDTH,
                                PROCESSING_HEIGHT, DISPLAY_FPS_LIMIT, JPEG_QUALITY)


class VideoUnavailable(Exception):
    """A readable source/permission error for Flask and Live View."""


LOGGER = logging.getLogger(__name__)


def _startup_trace(message):
    """Detailed driver diagnostics are opt-in through Python's DEBUG logging."""
    LOGGER.debug("Camera: %s", message)


def source_name(source, label=None):
    if source is None:
        return 'Not Selected'
    if isinstance(source, int):
        # The index is a device slot, not a guarantee of built-in/USB identity.
        return label or f"Camera {source}"
    if str(source).lower().startswith(("rtsp://", "http://", "https://")):
        return "IP Camera"
    return "Sample Video"


def is_file_source(source):
    return not isinstance(source, int) and source_name(source) == "Sample Video"


def open_video(source, configure_camera=True):
    """An integer is passed directly to VideoCapture (0 selects default camera)."""
    if source is None or isinstance(source, bool) or (isinstance(source, int) and source < 0):
        raise VideoUnavailable("Select a valid camera or configure a video source first.")
    if is_file_source(source) and not Path(source).is_file():
        raise VideoUnavailable("Selected video file is missing. Check the configured path before starting.")
    capture = None
    try:
        description = f"device {source}" if isinstance(source, int) else source_name(source)
        _startup_trace(f"Opening {description}: entering cv2.VideoCapture")
        capture = cv2.VideoCapture(source if isinstance(source, int) else str(source))
        _startup_trace("VideoCapture returned; checking isOpened")
        if not capture.isOpened():
            raise VideoUnavailable(_open_error(source))
        if isinstance(source, int) and configure_camera:
            # Requests only: some macOS/USB drivers ignore individual properties.
            for name, setting, value in (("width", cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH),
                                         ("height", cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT),
                                         ("buffer size", cv2.CAP_PROP_BUFFERSIZE, 1)):
                try:
                    _startup_trace(f"Setting {name} to {value}")
                    accepted = capture.set(setting, value)
                    _startup_trace(f"{name} request returned: {accepted}")
                except cv2.error:
                    _startup_trace(f"{name} unsupported; using driver default")
        _startup_trace("Reading the first camera/video frame")
        success, frame = capture.read()
        _startup_trace(f"First frame returned: success={success}, frame_present={frame is not None}")
        if not success or frame is None or frame.size == 0:
            raise VideoUnavailable(_open_error(source))
        return capture, frame
    except Exception as error:
        LOGGER.warning("Video source could not open: %s", source_name(source))
        if capture is not None:
            _startup_trace("Releasing failed camera/video capture")
            try:
                capture.release()
            except Exception:
                LOGGER.exception("Failed to release an unavailable video source")
            _startup_trace("Failed capture cleanup completed")
        if isinstance(error, VideoUnavailable):
            raise
        raise VideoUnavailable(_open_error(source)) from error


def _open_error(source, label=None):
    if isinstance(source, int):
        return (f"{source_name(source, label)} Not Available (device {source}). "
                "Check the connection and selected camera. Close other camera apps, then Refresh Cameras after stopping. "
                "On macOS, allow camera access for the app running Python (VS Code, Terminal, or Python) "
                "in System Settings → Privacy & Security → Camera, then restart that app and try again.")
    if is_file_source(source):
        return "Cannot read sample.mp4. Try a valid MP4 video with a supported codec."
    return "Cannot open the configured video stream. Check its address and connection."


def _metadata(capture, frame, source, label=None):
    fps = _capture_fps(capture)
    return dict(source=source_name(source, label), camera="connected", ai="not_started",
                camera_index=source if isinstance(source, int) else None,
                message=f"{source_name(source, label)} connected. Ready for YOLOv8.",
                resolution=f"{frame.shape[1]} × {frame.shape[0]}",
                fps=round(fps, 2) if math.isfinite(fps) and fps > 0 else None)


def _capture_fps(capture):
    """Some webcam drivers cannot report FPS; that must not stop the preview."""
    try:
        return float(capture.get(cv2.CAP_PROP_FPS))
    except (cv2.error, TypeError, ValueError):
        return 0


class VideoSource:
    """Own captures and cache status so polling never opens the camera."""

    def __init__(self, source, label=None, require_selection=False):
        self.source = source
        self.label = label
        self._lock = RLock()
        self._idle = Condition(self._lock)
        self._stop = Event()
        self._revision = 0
        self._require_selection = require_selection
        self._selected = not require_selection or (source is not None and not isinstance(source, int))
        self._captures = set()
        self._prepared = None
        self._preview_timer = None
        self._discovering = False
        self.discovery_warnings = []
        self._closed = False
        self._info = dict(source=source_name(source, label), camera="waiting", ai="not_started",
                          camera_index=source if isinstance(source, int) else None,
                          message='Select a camera before pressing Start Camera.' if source is None else f"{source_name(source, label)} is stopped. Press Start Camera to connect.",
                          resolution=None, fps=None)

    def info(self):
        with self._lock:
            return dict(self._info, source_revision=self._revision,
                        camera_selected=self._selected, stream_open=bool(self._captures),
                        active_camera_index=self.source if self._captures and isinstance(self.source, int) else None,
                        preview_pending=self._prepared is not None)

    def discover(self, limit=CAMERA_SCAN_LIMIT):
        """Bounded, explicit scan; never hold the owner lock during probes."""
        if type(limit) is not int or not 1 <= limit <= 5:
            raise ValueError('Camera discovery is limited to five indices.')
        with self._lock:
            if self._closed or self._captures or self._discovering:
                raise VideoUnavailable('Stop the current camera or wait for discovery to finish before refreshing.')
            self._discovering = True
        try:
            cameras, warnings = discover_cameras(limit, CAMERA_PROBE_TIMEOUT)
            with self._lock:
                self.discovery_warnings = warnings
            return cameras
        finally:
            with self._lock:
                self._discovering = False

    def select_camera(self, index, limit=CAMERA_SCAN_LIMIT):
        if type(index) is not int or not 0 <= index < limit:
            raise ValueError(f'Select a camera index between 0 and {limit - 1}.')
        with self._lock:
            if self._closed or self._captures or self._discovering:
                raise VideoUnavailable('Stop the current camera and wait for discovery/cleanup before switching.')
            changed = self.source != index
            self.source, self.label = index, f'Camera {index}'
            self._selected = True
            self._revision += 1
            self._info = dict(source=self.label, camera='waiting', ai='not_started',
                              camera_index=index, message=f'{self.label} selected. Press Start Camera.',
                              resolution=None, fps=None)
            return changed

    def start_camera(self, index):
        """Select/open once and reserve this capture for the browser's MJPEG request."""
        with self._lock:
            self.select_camera(index)
            capture, frame = self.open()
            self._prepared = (capture, frame)
            timer = Timer(CAMERA_PREVIEW_TIMEOUT, self._expire_preview, args=(capture,))
            timer.daemon = True
            self._preview_timer = timer
            try:
                timer.start()
            except Exception:
                self._prepared = None
                self._preview_timer = None
                self.release(capture)
                raise
            return self.info()

    def _expire_preview(self, capture):
        with self._lock:
            if self._prepared is not None and self._prepared[0] is capture:
                self.release(capture)
                self._info['message'] = 'Preview was not opened in time. Press Start Camera again.'

    def claim_prepared(self, expected_revision=None):
        """Use the same open capture; never reopen hardware for a stale feed URL."""
        with self._lock:
            if expected_revision is not None and expected_revision != self._revision:
                raise VideoUnavailable('Camera stream changed. Press Start Camera again.')
            if self._closed or self._stop.is_set() or self._prepared is None:
                raise VideoUnavailable('Start the selected camera first; the preview may have expired or stopped.')
            capture, frame = self._prepared
            self._prepared = None
            if self._preview_timer is not None:
                self._preview_timer.cancel()
                self._preview_timer = None
            return capture, frame

    def stop_requested(self):
        return self._stop.is_set()

    def request_stop(self, timeout=4):
        """Ask the generator to exit; never release a camera during capture.read()."""
        with self._idle:
            self._stop.set()
            self._revision += 1  # Invalidates unclaimed or stale browser streams.
            if self._prepared is not None:
                self.release(self._prepared[0])  # No read is in progress on this reservation.
            return self._idle.wait_for(lambda: not self._captures, timeout=timeout)

    def open(self, expected_revision=None):
        with self._lock:
            if self._closed:
                raise VideoUnavailable("The video source is shutting down. Restart Flask to reconnect.")
            if expected_revision is not None and expected_revision != self._revision:
                raise VideoUnavailable('Camera stream changed. Refresh Live View and press Start Camera again.')
            if self._discovering:
                raise VideoUnavailable('Please wait for camera discovery to finish.')
            if not self._selected:
                raise VideoUnavailable('Please select a camera first.')
            if self._stop.is_set() and self._captures:
                raise VideoUnavailable('Camera is still stopping. Wait and retry.')
            if self._captures:
                raise VideoUnavailable("Camera is already streaming in another Live View. Stop that stream before opening another.")
            if not self._captures:
                self._stop.clear()
            try:
                capture, frame = open_video(self.source)
            except VideoUnavailable as error:
                message = _open_error(self.source, self.label) if isinstance(self.source, int) else str(error)
                self._info.update(camera="not_connected", message=message, resolution=None, fps=None)
                raise VideoUnavailable(message) from error
            try:
                _startup_trace("Reading source metadata (FPS and resolution)")
                metadata = _metadata(capture, frame, self.source, self.label)
                _startup_trace("Source metadata ready")
            except Exception as error:
                capture.release()
                message = 'Camera disconnected or unavailable. Could not read camera information.'
                self._info.update(camera='not_connected', message=message, resolution=None, fps=None)
                raise VideoUnavailable(message) from error
            self._captures.add(capture)
            self._info = metadata
            LOGGER.info("Camera opened: %s (%s)", metadata['source'], metadata['resolution'])
            return capture, frame

    def probe(self):
        """Explicit Start action only. Release the probe before loading YOLO."""
        with self._lock:
            if self._captures:
                raise VideoUnavailable("Video is already streaming in another Live View. Stop that stream first.")
            capture, _ = self.open()
            try:
                return self.info()
            finally:
                self.release(capture)

    def release(self, capture, error=None):
        with self._lock:
            if capture not in self._captures:
                return  # A late old-stream close cannot overwrite a newly selected source.
            if self._prepared is not None and self._prepared[0] is capture:
                self._prepared = None
                if self._preview_timer is not None:
                    self._preview_timer.cancel()
                    self._preview_timer = None
            _startup_trace("Releasing owned camera/video capture")
            try:
                capture.release()
            except Exception:
                LOGGER.exception("OpenCV capture release failed")
                error = error or "Camera cleanup failed. Restart VisionGuard before reconnecting."
            self._captures.discard(capture)
            LOGGER.info("Camera stream cleanup completed: %s", source_name(self.source, self.label))
            if not self._captures:
                self._info.update(camera="not_connected" if error else "waiting",
                                  message=error or f"{source_name(self.source, self.label)} is stopped. Press Start Camera to reconnect.")
                self._idle.notify_all()

    def close_all(self):
        """Used on normal Python shutdown, including Ctrl+C."""
        with self._lock:
            self._closed = True
            self._stop.set()
            for capture in list(self._captures):
                self.release(capture)


def generate_frames(capture, frame, processor=None, loop=True, on_loop=None, should_stop=None,
                    include_source_frame=False, release_on_close=True):
    """Yield JPEGs; an owning VideoSource releases captures when requested.

    Standalone callers retain automatic release. Flask passes False because its
    owner also clears reservations, status and stop waiters in one cleanup path.
    """
    fps = _capture_fps(capture)
    fps = min(fps, DISPLAY_FPS_LIMIT) if math.isfinite(fps) and fps > 0 else min(25, DISPLAY_FPS_LIMIT)
    try:
        while True:
            if should_stop is not None and should_stop():
                break
            started = time.monotonic()
            source_frame = frame  # Preserve camera pixels before processing/preview resizing.
            scale = min(1, PROCESSING_WIDTH / frame.shape[1], PROCESSING_HEIGHT / frame.shape[0])
            if scale < 1:
                frame = cv2.resize(frame, (max(1, round(frame.shape[1] * scale)),
                                           max(1, round(frame.shape[0] * scale))))
            if processor is not None:
                frame = processor(frame, source_frame) if include_source_frame else processor(frame)
            if should_stop is not None and should_stop():
                break
            success, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
            if not success:
                raise VideoUnavailable("Could not encode the camera/video frame. Stop and retry.")
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + encoded.tobytes() + b"\r\n"
            if should_stop is not None and should_stop():
                break
            time.sleep(max(0, 1 / fps - (time.monotonic() - started)))
            success, frame = capture.read()
            if not success or frame is None or frame.size == 0:
                if not loop:
                    raise VideoUnavailable("Camera stopped delivering frames. Close other camera apps, check permission, and press Start Video again.")
                capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                success, frame = capture.read()
                if not success or frame is None or frame.size == 0:
                    raise VideoUnavailable("Could not restart the sample video. Check the file and retry.")
                if on_loop is not None:
                    on_loop()
    except cv2.error as error:
        raise VideoUnavailable("OpenCV lost the video source. Check the camera connection/permission and retry.") from error
    finally:
        if release_on_close:
            capture.release()
