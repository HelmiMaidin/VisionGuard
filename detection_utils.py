"""Validate individual YOLO/track values without losing other valid detections."""
from math import isfinite
from numbers import Integral, Real


def tracking_id(box):
    """Return a SQLite-safe integer track ID, or None for an unconfirmed ID."""
    try:
        if not box.is_track or box.id is None:
            return None
        value = box.id.item()
        if isinstance(value, bool) or not isinstance(value, Real):
            return None
        if isinstance(value, Integral):
            identity = int(value)
        else:
            if not isfinite(value) or not value.is_integer():
                return None
            identity = int(value)
        return identity if 0 <= identity < 2**63 else None
    except (AttributeError, TypeError, ValueError, OverflowError, IndexError, RuntimeError):
        return None


def detection_values(box):
    """Return (class ID, xyxy bounds, confidence), skipping malformed boxes."""
    try:
        raw_class = box.cls.item()
        if isinstance(raw_class, bool) or not isinstance(raw_class, Real):
            return None
        if not isfinite(raw_class) or int(raw_class) != raw_class:
            return None
        bounds = tuple(float(value) for value in box.xyxy[0].tolist())
        confidence = float(box.conf.item())
        if (len(bounds) != 4 or not all(isfinite(value) for value in bounds)
                or bounds[2] <= bounds[0] or bounds[3] <= bounds[1]
                or not isfinite(confidence) or not 0 <= confidence <= 1):
            return None
        return int(raw_class), bounds, confidence
    except (AttributeError, TypeError, ValueError, OverflowError, IndexError, RuntimeError):
        return None
