"""SQLite summary checks using temporary databases; no Flask/camera imports.

Run manually: .venv/bin/python -m unittest discover -s tests -p 'test_dashboard_data.py'
"""
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from flask import Flask, render_template

from database import Database
from incident_manager import behaviour_names


class DashboardDataTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Database(Path(self.directory.name) / 'test.db')

    def detection(self, identity, kind='person', confidence=.8, session='capture-1'):
        return dict(object_class=kind, tracking_id=identity, confidence=confidence,
                    camera_source='Test camera', session_id=session)

    def event(self, identity, kind='Intrusion', timestamp='2026-11-02T01:20:00+08:00'):
        return dict(event_id=f'{kind}-{identity}', session_id='capture-1',
                    event_type=kind, person_id=identity, timestamp=timestamp,
                    camera='Test camera')

    def test_empty_database_has_zero_totals_and_no_confidence(self):
        stats = self.database.get_dashboard_statistics()
        self.assertTrue(stats['available'])
        for key in ('person_count', 'vehicle_count', 'abnormal_count', 'new_count', 'detection_count'):
            self.assertEqual(stats[key], 0)
        self.assertIsNone(stats['average_confidence'])
        chart = self.database.get_activity_counts()
        self.assertTrue(chart['available'])
        self.assertFalse(chart['has_data'])
        self.assertEqual(len(chart['hours']), 6)

    def test_saved_tracks_are_counted_once_per_session_not_per_frame(self):
        records = [self.detection(1), *[self.detection(i + 2, kind)
                   for i, kind in enumerate(('car', 'motorcycle', 'bus', 'truck'))]]
        for _ in range(5):
            self.assertTrue(self.database.save_detections(records))
        stats = self.database.get_dashboard_statistics()
        self.assertEqual(stats['person_count'], 1)
        self.assertEqual(stats['vehicle_count'], 4)
        self.assertEqual(stats['detection_count'], 5)
        self.database.save_detections([self.detection(1, session='capture-2')])
        self.assertEqual(self.database.get_dashboard_statistics()['person_count'], 2)

    def test_confidence_uses_latest_100_and_review_does_not_remove_events(self):
        self.database.save_detections([self.detection(1, confidence=.1)])
        self.database.save_detections([self.detection(i, confidence=.9) for i in range(2, 102)])
        for kind in ('Intrusion', 'Loitering', 'Unusual Movement'):
            self.assertTrue(self.database.save_behaviour_event(self.event(1, kind), .9))
        self.database.save_behaviour_event(self.event(1), .9)  # duplicate event retry
        stats = self.database.get_dashboard_statistics()
        self.assertAlmostEqual(stats['average_confidence'], .9)
        self.assertEqual(stats['abnormal_count'], 3)
        self.assertEqual(stats['new_count'], 3)
        self.assertEqual([stats[key] for key in ('intrusion_count','loitering_count','movement_count')], [1,1,1])
        self.database.mark_alert_reviewed(self.database.get_recent_alerts(1)[0]['id'])
        reopened = Database(self.database.path)
        self.assertEqual(reopened.get_dashboard_statistics()['new_count'], 2)
        self.assertEqual(reopened.get_dashboard_statistics()['abnormal_count'], 3)

    def test_chart_groups_actual_records_across_midnight_and_excludes_old_data(self):
        self.database.save_detections([self.detection(1), self.detection(2, 'car'), self.detection(3, 'truck')])
        with closing(self.database._connect()) as connection, connection:
            connection.execute("UPDATE detections SET timestamp=CASE tracking_id WHEN 1 THEN '2026-11-01T23:10:00+08:00' WHEN 2 THEN '2026-11-02T02:10:00+08:00' ELSE '2026-11-01T20:00:00+08:00' END")
        self.database.save_behaviour_event(self.event(1), .8)
        self.database.save_behaviour_event(self.event(2, timestamp='2026-11-02T03:00:00+08:00'), .8)
        now = datetime(2026, 11, 2, 2, 30, tzinfo=ZoneInfo('Asia/Kuala_Lumpur'))
        chart = self.database.get_activity_counts(now)
        self.assertEqual([hour['hour'] for hour in chart['hours']], ['21:00','22:00','23:00','00:00','01:00','02:00'])
        self.assertEqual(chart['hours'][2]['humans'], 1)
        self.assertEqual(chart['hours'][4]['abnormal'], 1)
        self.assertEqual(chart['hours'][5]['vehicles'], 1)
        self.assertEqual(sum(hour['vehicles'] for hour in chart['hours']), 1)
        self.assertEqual(sum(hour['abnormal'] for hour in chart['hours']), 1)

    def test_read_failure_returns_safe_fallbacks(self):
        with patch.object(self.database, '_connect', side_effect=OSError('test storage offline')):
            with self.assertLogs('database', level='WARNING'):
                stats = self.database.get_dashboard_statistics()
                activity = self.database.get_activity_counts()
        self.assertFalse(stats['available'])
        self.assertFalse(activity['available'])
        self.assertEqual(stats['person_count'], 0)
        self.assertIsNone(stats['average_confidence'])

    def test_dashboard_template_empty_and_populated_without_starting_real_app(self):
        # Isolate template rendering: importing app.py would initialize the real DB.
        app = Flask(__name__, template_folder=str(Path(__file__).resolve().parents[1] / 'templates'))
        for path, endpoint in [('/', 'dashboard'), ('/live','live'), ('/detections','detections'),
                               ('/alerts','alerts'), ('/history','history'), ('/reports','reports'),
                               ('/settings','settings'), ('/users','users'), ('/api/alerts','alerts_api')]:
            app.add_url_rule(path, endpoint, lambda: '')

        app.jinja_env.globals['behaviour_names'] = behaviour_names
        app.jinja_env.globals['snapshot_url'] = lambda reference, enhanced=False: None

        def render():
            stats = self.database.get_dashboard_statistics()
            with app.test_request_context('/'):
                return render_template('dashboard.html', statistics=stats, alert_summary=stats,
                    activity=self.database.get_activity_counts(), overview_error=None,
                    overview_events=self.database.get_recent_events(20),
                    alert_records=self.database.get_recent_alerts(5), video={'source':'Test camera'},
                    page_name='Dashboard', page_heading='Surveillance overview', page_subtitle='Stored data')

        empty = render()
        self.assertIn('id="person-detection-count">0</strong>', empty)
        self.assertIn('id="average-detection-confidence">N/A</strong>', empty)
        self.assertIn('No behaviour events recorded yet.', empty)
        self.assertIn('No alerts recorded yet.', empty)
        self.assertNotIn('VG-001', empty)
        self.database.save_detections([self.detection(1, confidence=.82)])
        self.database.save_behaviour_event(self.event(1), .82)
        populated = render()
        self.assertIn('id="person-detection-count">1</strong>', populated)
        self.assertIn('id="average-detection-confidence">82.0', populated)
        self.assertIn('Person ID 1', populated)
        self.assertIn('data-record-kind="Intrusion"', populated)


if __name__ == '__main__':
    unittest.main()
