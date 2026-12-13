"""Lightweight brightness sensing and optional enhancement before YOLO."""

from threading import RLock

import cv2
import numpy as np


class LowLightEnhancer:
    MODES = ("auto", "on", "off")

    def __init__(self, mode="auto", gamma=1.35, clahe_clip=1.5,
                 clahe_blend=0.20, dark_threshold=55, bright_threshold=75,
                 confirm_frames=3, settings_provider=None):
        if not 0 <= dark_threshold < bright_threshold <= 255:
            raise ValueError("Brightness thresholds must satisfy 0 <= dark < bright <= 255.")
        if type(confirm_frames) is not int or confirm_frames < 1:
            raise ValueError("confirm_frames must be a positive integer.")
        # Cached objects: no new model or lookup table is loaded per frame.
        self.settings_provider = settings_provider
        self._lut = np.round((np.arange(256) / 255.0) ** (1.0 / gamma) * 255).astype(np.uint8)
        self._clahe = cv2.createCLAHE(clipLimit=clahe_clip, tileGridSize=(8, 8))
        self._blend = clahe_blend
        self._dark_threshold = dark_threshold
        self._bright_threshold = bright_threshold
        self._confirm_frames = confirm_frames
        self._lock = RLock()
        self.set_mode(mode)

    def set_mode(self, mode):
        """In-memory setting; changing it never resets the object tracker."""
        if not isinstance(mode, str) or mode not in self.MODES:
            raise ValueError("Low-light mode must be auto, on, or off.")
        with self._lock:
            if getattr(self, "_mode", None) != mode:
                self._mode = mode
                self.reset_scene()
            return self.status()

    def set_enabled(self, enabled):
        """Compatibility with the previous boolean control and benchmark."""
        return self.set_mode("on" if enabled else "off")

    def reset_scene(self):
        """A newly opened stream must measure its own unenhanced frames."""
        with self._lock:
            self._brightness = None
            self._auto_active = False
            self._pending_frames = 0
            self._state = "off" if self._mode == "off" else "waiting"
            self._error = None

    @staticmethod
    def calculate_brightness(frame):
        """Mean grayscale brightness of the ORIGINAL frame, on a 0–255 scale."""
        return cv2.mean(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))[0]

    def is_dark_scene(self, brightness):
        """Hysteresis plus consecutive frames; hold state inside the middle band."""
        change_needed = (brightness > self._bright_threshold if self._auto_active
                         else brightness < self._dark_threshold)
        self._pending_frames = self._pending_frames + 1 if change_needed else 0
        if self._pending_frames >= self._confirm_frames:
            self._auto_active = not self._auto_active
            self._pending_frames = 0
        return self._auto_active

    def enhance_low_light(self, frame):
        """Gentle gamma + blended CLAHE on lightness, preserving colour channels."""
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        lightness, a, b = cv2.split(lab)
        lightness = cv2.LUT(lightness, self._lut)
        contrast = self._clahe.apply(lightness)
        lightness = cv2.addWeighted(lightness, 1 - self._blend, contrast, self._blend, 0)
        return cv2.cvtColor(cv2.merge((lightness, a, b)), cv2.COLOR_LAB2BGR)

    def _sync_settings(self):
        if self.settings_provider is not None:
            mode = self.settings_provider()["low_light_mode"]
            if mode != self._mode:
                self._mode = mode
                self.reset_scene()

    def status(self):
        with self._lock:
            self._sync_settings()
            return dict(
                low_light_mode=self._mode,
                # Compatibility field: requested enhancement, including Auto's decision.
                low_light_enabled=self._mode == "on" or (self._mode == "auto" and self._auto_active),
                low_light=self._state,
                low_light_message=self._error,
                scene_brightness=round(self._brightness, 1) if self._brightness is not None else None,
            )

    def apply(self, frame):
        """Measure first, decide second, enhance before YOLO; errors pass through."""
        with self._lock:
            try:
                self._sync_settings()
                self._brightness = None
                self._brightness = self.calculate_brightness(frame)
                active = self._mode == "on" or (self._mode == "auto" and self.is_dark_scene(self._brightness))
                if not active:
                    self._state = "off" if self._mode == "off" else "waiting" if self._pending_frames else "not_required"
                    self._error = None
                    return frame
                enhanced = self.enhance_low_light(frame)
                self._state = "active"
                self._error = None
                return enhanced
            except Exception as error:
                self._pending_frames = 0
                self._state = "fallback"
                self._error = f"Low-light enhancement unavailable: {error}. Using the normal camera frame."
                return frame
