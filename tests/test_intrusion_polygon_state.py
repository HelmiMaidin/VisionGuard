"""User-run synthetic checks only; no Flask, camera, database, or model weights."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import numpy as np

from behaviour_detector import IntrusionManager


class IntrusionPolygonStateTests(unittest.TestCase):
    def setUp(self):
        self.database = Mock()
        self.database.save_behaviour_event.return_value = True
        self.manager = IntrusionManager(zone=(.5, .2, .9, .9), database=self.database, lost_buffer=3)
        self.session = self.manager.new_session('Synthetic Camera')
        self.manager.start_monitoring()
        self.frame = np.zeros((200, 400, 3), dtype=np.uint8)
        self.clock = patch('behaviour_detector.timestamp', return_value='2026-12-04T10:42:10+00:00')
        self.clock.start()
        self.addCleanup(self.clock.stop)

    @staticmethod
    def box(x=280, y=160, identity=7, cls=0, tracked=True):
        return SimpleNamespace(cls=np.array(cls), id=np.array(identity) if identity is not None else None,
                               conf=np.array(.9), is_track=tracked,
                               xyxy=np.array([[x-20, 10, x+20, y]], dtype=np.float64))

    def process(self, boxes=None, shape=(200, 400), tracking=True):
        result = SimpleNamespace(orig_shape=shape, boxes=[self.box()] if boxes is None else boxes)
        output, ids = self.session.annotate(self.frame.copy(), result, tracking_available=tracking)
        return output, ids

    def test_boundary_is_inside_and_body_overlap_without_feet_is_outside(self):
        for point in ((200, 40), (360, 180), (280, 40), (280, 180), (280, 160)):
            self.assertTrue(self.session.is_inside_zone(point, 400, 200))
        for point in ((199, 160), (361, 160), (280, 39), (280, 181)):
            self.assertFalse(self.session.is_inside_zone(point, 400, 200))
        _, ids = self.process([self.box(y=195)])
        self.assertEqual(ids, set())
        self.database.save_behaviour_event.assert_not_called()

    def test_processing_frame_size_not_source_or_browser_size_controls_polygon(self):
        _, ids = self.process([self.box(x=560, y=320)], shape=(400, 800))
        self.assertEqual(ids, {7})
        reading = self.session.debug_people[0]
        self.assertEqual(reading['bottom_centre'], [280, 160])
        self.assertTrue(reading['inside'])
        np.testing.assert_array_equal(self.session.zone_polygon(400, 200),
                                      [[200, 40], [360, 40], [360, 180], [200, 180]])
        self.assertEqual(self.session.debug_frame['width'], 400)
        self.assertEqual(self.session.debug_frame['result_width'], 800)

    def test_invalid_or_missing_ids_do_not_disable_a_valid_tracked_person(self):
        boxes = [self.box(identity=float('nan')), self.box(identity=2.5),
                 self.box(identity=-1), self.box(identity=None, tracked=False),
                 self.box(y=float('inf'), identity=3), self.box(identity=8), self.box(cls=2, identity=9)]
        _, ids = self.process(boxes)
        self.assertEqual(ids, {8})
        self.assertIsNone(self.session.error)
        self.assertEqual(len(self.manager.events), 1)
        self.assertEqual(self.manager.events[0]['person_id'], 8)
        self.assertEqual(len(self.session.debug_people), 6)  # Vehicle ignored.
        self.assertTrue(all(row['skipped_reason'] for row in self.session.debug_people[:5]))

    def test_stay_is_suppressed_but_exit_and_reentry_start_a_new_incident(self):
        self.process([self.box(x=80)])
        self.process()
        first_id = self.database.save_behaviour_event.call_args.args[0]['event_id']
        self.assertEqual(self.session.debug_people[0]['action'], 'entry_event_created')
        for _ in range(5):
            self.process()
        self.assertEqual(self.database.save_behaviour_event.call_count, 1)
        self.assertTrue(self.session.debug_people[0]['suppressed_by_state'])
        self.process([self.box(x=80)])
        self.assertEqual(self.session.debug_people[0]['action'], 'exit_state_reset')
        self.process()
        second_id = self.database.save_behaviour_event.call_args.args[0]['event_id']
        self.assertNotEqual(first_id, second_id)
        self.assertEqual(self.database.save_behaviour_event.call_count, 2)

    def test_other_behaviours_in_current_visit_still_update_the_same_incident(self):
        self.process()
        first_id = self.database.save_behaviour_event.call_args.args[0]['event_id']
        for kind in ('Loitering', 'Unusual Movement'):
            self.session.save_behaviour_event(dict(event_id=uuid4().hex, session_id=self.session.session_id,
                camera='Synthetic Camera', person_id=7, event_type=kind, timestamp='2026-12-04T10:42:12+00:00'))
            saved = self.database.save_behaviour_event.call_args.args[0]
            self.assertEqual(saved['event_id'], first_id)
        self.assertEqual(saved['event_type'], 'Intrusion, Loitering, Unusual Movement')

    def test_brief_tracking_loss_is_not_an_exit_and_tracker_gate_is_visible(self):
        self.process(tracking=False)
        self.database.save_behaviour_event.assert_not_called()
        self.assertEqual(self.session.debug_people[0]['action'], 'tracking_unavailable')
        self.process()
        self.process([])
        self.process()
        self.assertEqual(self.database.save_behaviour_event.call_count, 1)
        self.assertEqual(self.session.debug_people[0]['action'], 'suppressed_already_inside')

    def test_preview_border_does_not_mean_monitoring_is_active(self):
        self.manager.stop_monitoring()
        self.process()
        self.database.save_behaviour_event.assert_not_called()
        self.assertEqual(self.session.debug_people[0]['action'], 'monitoring_stopped')


if __name__ == '__main__':
    unittest.main()
