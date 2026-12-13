"""Validated SQLite settings with a small in-memory snapshot for video frames."""
import json
from math import isfinite
from threading import RLock


DEFAULT_SETTINGS = dict(detection_confidence=0.50, loitering_threshold=10.0,
                        unusual_movement_threshold=300.0, low_light_mode='auto')
SETTING_RANGES = dict(detection_confidence=(0.10, 0.95),
                      loitering_threshold=(1.0, 3600.0),
                      unusual_movement_threshold=(1.0, 10000.0))


def validate_settings(values):
    if not isinstance(values, dict) or not values or set(values) - DEFAULT_SETTINGS.keys():
        raise ValueError('Send one or more supported settings as a JSON object.')
    for key, value in values.items():
        if key == 'low_light_mode':
            if not isinstance(value, str) or value not in ('auto', 'on', 'off'):
                raise ValueError('Low-light mode must be auto, on, or off.')
        else:
            try:
                numeric = type(value) in (int, float) and isfinite(value)
            except OverflowError:
                numeric = False
            if not numeric:
                raise ValueError(f'{key.replace("_", " ").capitalize()} must be a finite number.')
            low, high = SETTING_RANGES[key]
            if not low <= value <= high:
                raise ValueError(f'{key.replace("_", " ").capitalize()} must be between {low:g} and {high:g}.')
    return dict(values)


class SettingsStore:
    def __init__(self, database):
        self.database = database
        self._lock = RLock()
        self._values = DEFAULT_SETTINGS.copy()
        self.error = None
        self.reload()

    def snapshot(self):
        # No SQLite access from the frame-processing path.
        with self._lock:
            return self._values.copy()

    def reload(self):
        with self._lock:
            rows = self.database.load_settings(DEFAULT_SETTINGS)
            if rows is None:
                self.error = 'Settings storage is unavailable. Using the last loaded values or safe defaults.'
                return False
            values = DEFAULT_SETTINGS.copy()
            invalid = []
            for key, raw in rows.items():
                if key not in DEFAULT_SETTINGS:
                    continue
                try:
                    values.update(validate_settings({key: json.loads(raw)}))
                except (ValueError, TypeError):
                    invalid.append(key)
            self._values = values
            self.error = ('Invalid stored settings were replaced with safe defaults. Save to repair them.'
                          if invalid else None)
            return True

    def update(self, changes):
        changes = validate_settings(changes)
        with self._lock:
            values = {**self._values, **changes}
            if not self.database.save_settings(values):
                self.error = 'Settings could not be saved. Existing settings remain unchanged. Please retry.'
                raise OSError(self.error)
            self._values = values
            self.error = None
            return values.copy()
