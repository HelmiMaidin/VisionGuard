"""Local camera limits; the user selects the active index in Live View."""

CAMERA_SCAN_LIMIT = 5  # Check indices 0–4; never guess built-in/USB device names.
CAMERA_PROBE_TIMEOUT = 2.0  # Seconds per isolated probe, including OpenCV import.
CAMERA_PREVIEW_TIMEOUT = 30.0  # Release a started camera if no stream claims it.
