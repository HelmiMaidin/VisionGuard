"""Synthetic intrusion checks; no app import, camera access, or real database."""
import unittest
from unittest.mock import Mock

import numpy as np
from ultralytics.engine.results import Results

from behaviour_detector import IntrusionManager


class IntrusionDebugTests(unittest.TestCase):
    def setUp(self):
        self.database = Mock()
        self.database.save_behaviour_event.return_value = True
        self.manager = IntrusionManager(database=self.database)
        self.session = self.manager.new_session('Synthetic camera')

    def frame(self, x=80, y=160, width=400, height=200, tracked=True,
              tracking_available=True):
        image = np.zeros((height, width, 3), dtype=np.uint8)
        row = [x - 20, 10, x + 20, y]
        row += [7, .9, 0] if tracked else [.9, 0]
        result = Results(image, path='', names={0: 'person'},
                         boxes=np.array([row], dtype=np.float32))
        self.session.annotate(image, result, tracking_available=tracking_available)
        return self.manager.status()['intrusion_debug']['sessions'][0]

    def test_preview_exposes_person_but_never_triggers(self):
        self.manager.save_zone([.5, .2, .9, .9])
        debug = self.frame(x=280)
        self.assertTrue(debug['people'][0]['inside'])
        self.assertEqual(debug['people'][0]['person_id'], 7)
        self.assertEqual(debug['people'][0]['bottom_centre'], [280, 160])
        self.assertFalse(self.manager.status()['intrusion_debug']['monitoring_enabled'])
        self.assertEqual(debug['zone_pixels'], [200, 40, 360, 180])
        self.database.save_behaviour_event.assert_not_called()

    def test_entry_stay_exit_reentry_reaches_storage_once_per_entry(self):
        self.manager.save_zone([.5, .2, .9, .9])
        self.manager.start_monitoring()
        self.frame(x=80)
        debug = self.frame(x=280)
        self.assertEqual(debug['last_intrusion']['storage'], 'saved')
        self.assertEqual(self.manager.status()['intrusion_status'], 'intrusion_detected')
        for _ in range(5):
            self.frame(x=280)
        self.assertEqual(self.database.save_behaviour_event.call_count, 1)
        self.frame(x=80)
        self.frame(x=280)
        self.assertEqual(self.database.save_behaviour_event.call_count, 2)
        events = [call.args[0] for call in self.database.save_behaviour_event.call_args_list]
        self.assertTrue(all(event['event_type'] == 'Intrusion' for event in events))
        self.assertNotEqual(events[0]['event_id'], events[1]['event_id'])

    def test_scaled_frame_and_bottom_centre_not_body_overlap(self):
        self.manager.save_zone([.5, .2, .9, .9])
        self.manager.start_monitoring()
        # Part of the box overlaps the zone, but its bottom-centre is below it.
        debug = self.frame(x=280, y=195)
        self.assertFalse(debug['people'][0]['inside'])
        self.database.save_behaviour_event.assert_not_called()
        debug = self.frame(x=560, y=320, width=800, height=400)
        self.assertEqual(debug['zone_pixels'], [400, 80, 720, 360])
        self.assertTrue(debug['people'][0]['inside'])
        self.assertEqual(self.database.save_behaviour_event.call_count, 1)

    def test_missing_ids_tracker_and_storage_failure_are_visible(self):
        self.manager.save_zone([.5, .2, .9, .9])
        self.manager.start_monitoring()
        debug = self.frame(x=280, tracked=False)
        self.assertIsNone(debug['people'][0]['person_id'])
        self.database.save_behaviour_event.assert_not_called()
        debug = self.frame(x=280, tracking_available=False)
        self.assertFalse(debug['tracking_available'])
        self.database.save_behaviour_event.assert_not_called()
        self.database.save_behaviour_event.return_value = False
        debug = self.frame(x=280)
        self.assertEqual(debug['last_intrusion']['storage'], 'pending_retry')
        self.assertEqual(self.manager.status()['intrusion_status'], 'intrusion_detected')


if __name__ == '__main__':
    unittest.main()
