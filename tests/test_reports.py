"""Manual-only Reports checks; temporary SQLite and isolated Jinja, no real app import."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from flask import Flask, render_template

from database import Database, REPORT_PERIODS
from incident_manager import behaviour_names


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.db = Database(Path(self.directory.name) / 'test.db')
        self.now = datetime(2026, 11, 9, 12, tzinfo=ZoneInfo('Asia/Kuala_Lumpur'))

    def detection(self, identity, at, kind='person', confidence=.8):
        self.db.save_detections([dict(tracking_id=identity, object_class=kind,
            confidence=confidence, camera_source='Camera 1', session_id='test')])
        with closing(self.db._connect()) as connection, connection:
            connection.execute('UPDATE detections SET timestamp=? WHERE tracking_id=?', (at, identity))

    def event(self, identity, at, kind='Intrusion'):
        self.db.save_behaviour_event(dict(event_id=f'event-{identity}', person_id=identity,
            event_type=kind, timestamp=at, camera='Camera 1', session_id='test'), .8)

    def report(self, period='all'):
        return self.db.get_report_data(period, now=self.now)

    def test_empty_and_storage_unavailable_are_distinct(self):
        report = self.report('today')
        self.assertTrue(report['available'])
        self.assertFalse(report['has_data'])
        self.assertEqual(report['summary']['abnormal_count'], 0)
        self.assertIsNone(report['summary']['average_confidence'])
        self.assertEqual(report['trend'], [dict(day='2026-11-09', detections=0, events=0)])
        with patch.object(self.db, '_connect', side_effect=OSError('test offline')):
            with self.assertLogs('database', level='WARNING'):
                failed = self.report('7days')
        self.assertFalse(failed['available'])
        self.assertEqual(failed['period'], '7days')

    def test_all_time_counts_share_dashboard_rules_and_vehicle_classes(self):
        self.detection(1, '2026-11-09T01:00:00+08:00')
        for identity, kind in enumerate(('car','motorcycle','bus','truck'), 2):
            self.detection(identity, '2026-11-09T01:00:00+08:00', kind)
        for identity, kind in enumerate(('Intrusion','Loitering','Unusual Movement'), 1):
            self.event(identity, '2026-11-09T01:00:00+08:00', kind)
        report = self.report()
        dashboard = self.db.get_dashboard_statistics()
        self.assertEqual(report['summary'], dashboard)
        self.assertEqual(report['summary']['person_count'], 1)
        self.assertEqual(report['summary']['vehicle_count'], 4)
        self.assertEqual(report['summary']['abnormal_count'], 3)
        self.assertEqual(report['events'], {'Intrusion':1,'Loitering':1,'Unusual Movement':1})
        self.assertEqual(report['severity'], {'High':1,'Medium':2,'Low':0})
        self.assertEqual(report['trend'], [dict(day='2026-11-09', detections=5, events=3)])

    def test_consistent_local_calendar_boundaries_for_all_sections(self):
        for identity, at in enumerate(('2026-11-02T23:59:59+08:00', '2026-11-03T00:00:00+08:00',
                '2026-11-08T23:59:59+08:00', '2026-11-09T00:00:00+08:00',
                '2026-11-10T00:00:00+08:00'), 1):
            self.detection(identity, at)
            self.event(identity, at)
        seven = self.report('7days')
        self.assertEqual(seven['start'], '2026-11-03')
        self.assertEqual(seven['end'], '2026-11-09')
        self.assertEqual(seven['summary']['person_count'], 3)
        self.assertEqual(seven['summary']['abnormal_count'], 3)
        self.assertEqual(seven['summary']['new_count'], 3)
        self.assertEqual(seven['severity']['High'], 3)
        self.assertEqual(len(seven['recent_incidents']), 3)
        self.assertEqual(len(seven['trend']), 7)
        self.assertEqual(sum(day['detections'] for day in seven['trend']), 3)
        self.assertEqual(sum(day['events'] for day in seven['trend']), 3)
        today = self.report('today')
        self.assertEqual(today['summary']['person_count'], 1)
        self.assertEqual(today['recent_incidents'][0]['tracking_id'], 4)
        self.assertEqual(len(self.report('30days')['trend']), 30)
        self.assertEqual(self.report('30days')['summary']['person_count'], 4)

    def test_utc_event_time_is_saved_and_grouped_as_malaysia_date(self):
        self.event(1, '2026-11-08T16:01:00+00:00')
        report = self.report('today')
        self.assertEqual(report['summary']['abnormal_count'], 1)
        self.assertEqual(report['trend'][0]['day'], '2026-11-09')
        self.assertEqual(report['recent_incidents'][0]['timestamp'][:10], '2026-11-09')

    def test_mean_ignores_invalid_scores_and_report_uses_entire_period(self):
        for identity, score in enumerate((.6, .8, -1, 2, 'invalid', float('inf')), 1):
            self.detection(identity, '2026-11-09T01:00:00+08:00', confidence=score)
        self.assertAlmostEqual(self.report('today')['summary']['average_confidence'], .7)
        self.db.delete_all_detections()
        self.detection(1, '2026-11-09T01:00:00+08:00', confidence=.5)
        for identity in range(2, 102):
            self.detection(identity, '2026-11-09T01:00:00+08:00', confidence=.9)
        self.assertAlmostEqual(self.report()['summary']['average_confidence'], (100*.9+.5)/101)
        self.assertAlmostEqual(self.db.get_dashboard_statistics()['average_confidence'], .9)

    def test_deletion_review_and_reload_reflect_real_rows(self):
        self.event(1, '2026-11-09T01:00:00+08:00')
        self.event(2, '2026-11-09T02:00:00+08:00', 'Loitering')
        self.db.mark_alert_reviewed(self.db.get_alerts()[0]['id'])
        self.assertEqual(self.report()['summary']['new_count'], 1)
        self.db.delete_alert(self.db.get_alerts()[0]['id'])
        self.assertEqual(self.report()['summary']['alert_count'], 1)
        self.assertEqual(self.report()['summary']['abnormal_count'], 2)
        self.db.delete_event(self.db.get_recent_events()[0]['id'])
        reloaded = Database(self.db.path).get_report_data('all', now=self.now)
        self.assertEqual(reloaded['summary']['abnormal_count'], 1)
        self.assertEqual(len(reloaded['recent_incidents']), 1)

    def test_period_allowlist(self):
        for invalid in ('yesterday', "all' OR 1=1", None, []):
            with self.assertRaises(ValueError):
                self.db.get_report_data(invalid)

    def test_template_empty_state_and_real_evidence_button(self):
        app = Flask(__name__, template_folder=str(Path(__file__).resolve().parents[1] / 'templates'))
        app.jinja_env.globals['behaviour_names'] = behaviour_names
        app.jinja_env.globals['snapshot_url'] = lambda reference, enhanced=False: ('/evidence/test_enhanced.jpg' if enhanced else '/evidence/test.jpg') if reference else None
        for path, endpoint in [('/', 'dashboard'),('/live','live'),('/detections','detections'),('/alerts','alerts'),
                ('/history','history'),('/reports','reports'),('/settings','settings'),('/users','users'),('/api/alerts','alerts_api')]:
            app.add_url_rule(path, endpoint, lambda: '')
        def render(report):
            with app.test_request_context('/reports'):
                return render_template('reports.html', report=report, periods=REPORT_PERIODS,
                    alert_summary=self.db.get_alert_summary(), page_name='Reports', page_heading='Reports', page_subtitle='Stored data')
        empty = render(self.report())
        self.assertIn('No report data available for this period.', empty)
        self.assertIn('N/A', empty)
        self.event(1, '2026-11-09T01:00:00+08:00')
        report = self.report()
        report['recent_incidents'][0]['snapshot_path'] = 'event_snapshots/test.jpg'
        page = render(report)
        self.assertIn('Original Evidence', page)
        self.assertIn('Enhanced Evidence', page)
        self.assertIn('data-evidence-url="/evidence/test.jpg"', page)
        self.assertIn('Total Intrusions', page)
        self.assertNotIn('generation and export will be connected', page)


if __name__ == '__main__':
    unittest.main()
