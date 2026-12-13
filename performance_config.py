"""Lightweight runtime limits. Restart VisionGuard after editing these values."""

AI_FRAME_SKIP = 2  # 1 = every frame; 2 = every second frame (including frame 1).
CAMERA_WIDTH = 1280  # Requested camera capture size; driver support varies.
CAMERA_HEIGHT = 720
# Keep the previous 960-pixel processing width: movement thresholds use pixels/s.
PROCESSING_WIDTH = 960
PROCESSING_HEIGHT = 720
DISPLAY_FPS_LIMIT = 30
JPEG_QUALITY = 80
# Evidence is separate from the bandwidth-friendly MJPEG preview quality.
EVIDENCE_JPEG_QUALITY = 93
EVIDENCE_BUFFER_FRAMES = 5  # Original-resolution fresh inference frames, per stream.
EVIDENCE_MAX_AGE = 0.75  # Seconds; never use an old visit / processing stall.
CACHED_BOX_MAX_AGE = 0.25  # Seconds; older boxes force fresh inference.
DETECTION_CACHE_LIMIT = 4096  # Recently saved IDs, not every ID ever observed.
REMOVED_TRACK_LIMIT = 1000  # Retired tracks only; active/lost tracks are untouched.
ALERT_POLL_INTERVAL = 5000  # Milliseconds; completion-based, no overlapping polls.
VIDEO_STATUS_POLL_INTERVAL = 2000

STARTUP_DIAGNOSTICS = False  # Opt in to a 30-second initialization traceback.
