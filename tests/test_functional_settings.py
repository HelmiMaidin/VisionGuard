"""Run manually: .venv/bin/python -m unittest discover -s tests -p test_functional_settings.py"""
import json
from pathlib import Path
import tempfile
import unittest

from database import Database
from settings_store import DEFAULT_SETTINGS, SettingsStore


class FunctionalSettingsTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Database(Path(self.directory.name) / 'settings-test.db')
        self.store = SettingsStore(self.database)

    def test_defaults_and_restart_persistence(self):
        self.assertEqual(self.store.snapshot(), DEFAULT_SETTINGS)
        saved = dict(detection_confidence=.7, loitering_threshold=5,
                     unusual_movement_threshold=240, low_light_mode='on')
        self.store.update(saved)
        restarted = SettingsStore(Database(self.database.path))
        self.assertEqual(restarted.snapshot(), saved)

    def test_invalid_partial_update_cannot_change_any_value(self):
        for invalid in ({'detection_confidence': .96}, {'loitering_threshold': 0},
                        {'unusual_movement_threshold': -1}, {'low_light_mode': 'night'},
                        {'loitering_threshold': True}, {'detection_confidence': '0.5'},
                        {'unusual_movement_threshold': float('nan')},
                        {'loitering_threshold': 10**400}, {}, [], {'unknown': 1},
                        {'low_light_mode': 'off', 'detection_confidence': .01}):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    self.store.update(invalid)
                self.assertEqual(self.store.snapshot(), DEFAULT_SETTINGS)
        self.assertEqual(SettingsStore(self.database).snapshot(), DEFAULT_SETTINGS)

    def test_failed_save_preserves_live_snapshot(self):
        self.database.save_settings = lambda values: False
        with self.assertRaises(OSError):
            self.store.update({'low_light_mode': 'off'})
        self.assertEqual(self.store.snapshot(), DEFAULT_SETTINGS)

    def test_missing_keys_are_seeded_and_bad_values_fall_back(self):
        # A minimal adapter simulates old/corrupt stored data without touching user data.
        class OldStorage:
            def load_settings(self, defaults):
                return {'detection_confidence': json.dumps(.8), 'low_light_mode': 'broken'}
        recovered = SettingsStore(OldStorage())
        self.assertEqual(recovered.snapshot(), {**DEFAULT_SETTINGS, 'detection_confidence': .8})
        self.assertIsNotNone(recovered.error)

    def test_unavailable_storage_has_defaults_and_recovers(self):
        original = self.database.load_settings
        self.database.load_settings = lambda defaults: None
        offline = SettingsStore(self.database)
        self.assertEqual(offline.snapshot(), DEFAULT_SETTINGS)
        self.assertIsNotNone(offline.error)
        self.database.load_settings = original
        self.assertTrue(offline.reload())
        self.assertIsNone(offline.error)

    def test_snapshot_cannot_be_mutated_by_caller(self):
        values = self.store.snapshot()
        values['low_light_mode'] = 'off'
        self.assertEqual(self.store.snapshot()['low_light_mode'], 'auto')

    def test_existing_behaviour_session_uses_saved_thresholds(self):
        from behaviour_detector import IntrusionManager
        manager = IntrusionManager(loitering_threshold=10, movement_threshold=300,
                                   settings_provider=self.store.snapshot)
        session = manager.new_session('Test camera')
        self.store.update({'loitering_threshold': 5, 'unusual_movement_threshold': 250})
        manager.status()  # Synchronizes existing sessions without restarting monitoring.
        self.assertEqual(session.loitering.threshold, 5)
        self.assertEqual(session.movement.threshold, 250)
        self.assertEqual(session.movement.confirm_frames, 3)
        self.assertIn(session, manager.sessions)

    def test_low_light_uses_saved_mode_and_existing_enhancement(self):
        import numpy as np
        from low_light import LowLightEnhancer
        enhancer = LowLightEnhancer(settings_provider=self.store.snapshot)
        frame = np.full((32, 32, 3), 30, dtype=np.uint8)
        self.store.update({'low_light_mode': 'off'})
        self.assertIs(enhancer.apply(frame), frame)
        self.store.update({'low_light_mode': 'on'})
        self.assertGreater(float(enhancer.apply(frame).mean()), float(frame.mean()))
        self.assertEqual(enhancer.status()['low_light'], 'active')


if __name__ == '__main__':
    unittest.main()
