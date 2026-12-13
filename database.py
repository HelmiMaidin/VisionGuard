"""Local SQLite storage. Each operation owns its connection; errors are nonfatal."""
from contextlib import closing, contextmanager
from collections import OrderedDict
from datetime import datetime, timedelta
import logging
import json
from pathlib import Path
import sqlite3
from threading import RLock
from time import monotonic
from uuid import uuid4
from zoneinfo import ZoneInfo
from alert_config import EVENT_SEVERITY
from incident_manager import behaviour_names
from detection_utils import detection_values, tracking_id

from performance_config import DETECTION_CACHE_LIMIT

LOGGER = logging.getLogger(__name__)
ALERT_MESSAGES = {
    'Intrusion': 'Person entered the restricted zone.',
    'Loitering': 'Person remained in the restricted zone beyond the loitering threshold.',
    'Unusual Movement': 'Person movement exceeded the configured pixel-speed threshold.',
}

ALERT_SELECT = '''SELECT a.*, e.confidence, e.dwell_time, e.movement_value
                  FROM alerts a JOIN behaviour_events e ON e.id=a.event_id'''
SUPPORTED_EVENTS_SQL = '(' + ' OR '.join(
    "instr(', ' || event_type || ', ', ', " + name + ", ') > 0"
    for name in ('Intrusion', 'Loitering', 'Unusual Movement')) + ')'

ALERT_SUMMARY = '''SELECT COUNT(*) AS alert_count,
    COALESCE(SUM(status='New'),0) AS new_count, COALESCE(MAX(id),0) AS latest_id,
    (SELECT COUNT(*) FROM behaviour_events
     WHERE ''' + SUPPORTED_EVENTS_SQL + ''') AS abnormal_count
    FROM alerts'''

REPORT_PERIODS = {'all': 'All Time', 'today': 'Today', '7days': 'Last 7 Days', '30days': 'Last 30 Days'}
BEHAVIOUR_TYPES = ('Intrusion', 'Loitering', 'Unusual Movement')


class Database:
    def __init__(self, path, timezone='Asia/Kuala_Lumpur', severity=None, snapshots=None):
        self.path = Path(path)
        self.snapshots = snapshots
        self.timezone = ZoneInfo(timezone)
        self.severity = (severity if severity is not None else EVENT_SEVERITY).copy()
        self.error = None
        self._lock = RLock()
        self._pending = {}
        self._deleted_incidents = set()  # Block current-session callbacks/retries after master deletion.
        self._dismissed_alerts = set()  # Alert deletion does not delete or re-alert its existing master.
        self._master_deleted_before = None
        self._retry_at = 0
        self.push_enqueue = None  # Optional transactional queue writer; no network here.
        self.initialize()

    def local_time(self, value=None):
        moment = datetime.fromisoformat(value) if value else datetime.now(self.timezone)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=self.timezone)
        return moment.astimezone(self.timezone).isoformat(timespec='seconds')

    def _connect(self):
        connection = sqlite3.connect(self.path, timeout=.1)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys=ON')
        return connection

    def _failed(self, error):
        with self._lock:
            if self.error != str(error):
                LOGGER.warning('SQLite unavailable; surveillance continues: %s', error)
            self.error = str(error)

    def initialize(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(self._connect()) as connection, connection:
                connection.execute('PRAGMA journal_mode=WAL')
                connection.executescript('''
                    CREATE TABLE IF NOT EXISTS detections (
                        id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL,
                        object_class TEXT NOT NULL, tracking_id INTEGER NOT NULL,
                        confidence REAL NOT NULL, camera_source TEXT NOT NULL,
                        session_id TEXT NOT NULL, created_at TEXT NOT NULL,
                        UNIQUE(session_id, tracking_id, object_class)
                    );
                    CREATE TABLE IF NOT EXISTS behaviour_events (
                        id INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE,
                        session_id TEXT NOT NULL, event_type TEXT NOT NULL,
                        tracking_id INTEGER NOT NULL, timestamp TEXT NOT NULL,
                        confidence REAL, dwell_time REAL, movement_value REAL,
                        camera_source TEXT NOT NULL, severity TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'New', snapshot_path TEXT,
                        created_at TEXT NOT NULL,
                        notification_status TEXT NOT NULL DEFAULT 'not_sent',
                        notification_due_at TEXT, notification_sent_at TEXT,
                        notification_attempted_at TEXT, notification_message_id INTEGER,
                        notification_error TEXT, notification_attempts INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE INDEX IF NOT EXISTS idx_events_time ON behaviour_events(timestamp);
                    CREATE INDEX IF NOT EXISTS idx_detections_time ON detections(timestamp);
                    CREATE TABLE IF NOT EXISTS alerts (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        event_id INTEGER NOT NULL UNIQUE REFERENCES behaviour_events(id),
                        event_type TEXT NOT NULL, tracking_id INTEGER NOT NULL,
                        timestamp TEXT NOT NULL, camera_source TEXT NOT NULL,
                        severity TEXT NOT NULL, message TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'New' CHECK(status IN ('New','Reviewed')),
                        snapshot_path TEXT, created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts(status,id);
                    CREATE TABLE IF NOT EXISTS incident_detections (
                        incident_id INTEGER NOT NULL REFERENCES behaviour_events(id) ON DELETE CASCADE,
                        detection_id INTEGER NOT NULL REFERENCES detections(id) ON DELETE CASCADE,
                        PRIMARY KEY (incident_id, detection_id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_incident_detection ON incident_detections(detection_id);
                ''')
                self._upgrade_alert_ids(connection)
                self._upgrade_notifications(connection)
            self.error = None
            return True
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return False

    @staticmethod
    def _upgrade_alert_ids(connection):
        """Preserve existing alert rows; never reuse IDs consumed by polling clients.

        Runs only during normal app startup. Alerts has no referencing child table.
        A failed upgrade rolls back the rename/copy/drop together.
        """
        schema = connection.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='alerts'").fetchone()
        if schema and 'AUTOINCREMENT' not in schema['sql'].upper():
            connection.execute('BEGIN IMMEDIATE')
            connection.execute('ALTER TABLE alerts RENAME TO alerts_before_id_upgrade')
            connection.execute('''CREATE TABLE alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id INTEGER NOT NULL UNIQUE REFERENCES behaviour_events(id),
                event_type TEXT NOT NULL, tracking_id INTEGER NOT NULL,
                timestamp TEXT NOT NULL, camera_source TEXT NOT NULL,
                severity TEXT NOT NULL, message TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'New' CHECK(status IN ('New','Reviewed')),
                snapshot_path TEXT, created_at TEXT NOT NULL)''')
            connection.execute('INSERT INTO alerts SELECT * FROM alerts_before_id_upgrade')
            connection.execute('DROP TABLE alerts_before_id_upgrade')
            connection.execute('CREATE INDEX idx_alerts_status ON alerts(status,id)')

    @staticmethod
    def _upgrade_notifications(connection):
        """Keep optional provider-neutral delivery metadata for future mobile work.

        This migration does not start the notification worker. Existing values
        are historical metadata only; a future delivery channel must not replay them.
        Schema additions run only during normal user-started app initialization.
        """
        columns = {row['name'] for row in connection.execute('PRAGMA table_info(behaviour_events)')}
        additions = {
            'notification_status': "TEXT NOT NULL DEFAULT 'not_sent'",
            'notification_due_at': 'TEXT', 'notification_sent_at': 'TEXT',
            'notification_attempted_at': 'TEXT', 'notification_message_id': 'INTEGER',
            'notification_error': 'TEXT', 'notification_attempts': 'INTEGER NOT NULL DEFAULT 0',
        }
        for name, declaration in additions.items():
            if name not in columns:
                connection.execute(f'ALTER TABLE behaviour_events ADD COLUMN {name} {declaration}')
        connection.execute('CREATE INDEX IF NOT EXISTS idx_notifications_due '
                           'ON behaviour_events(notification_status,notification_due_at)')

    def load_settings(self, defaults):
        """Create/seed only the settings table; existing surveillance rows stay intact."""
        try:
            with closing(self._connect()) as connection, connection:
                connection.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
                connection.executemany('INSERT OR IGNORE INTO settings (key,value) VALUES (?,?)',
                                      [(key, json.dumps(value)) for key, value in defaults.items()])
                rows = dict(connection.execute('SELECT key,value FROM settings').fetchall())
            return rows
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return None

    def save_settings(self, values):
        """Commit all validated values together, including recovery after a failed startup."""
        try:
            with closing(self._connect()) as connection, connection:
                connection.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
                connection.executemany('INSERT INTO settings (key,value) VALUES (?,?) '
                                      'ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                                      [(key, json.dumps(value, allow_nan=False)) for key, value in values.items()])
            return True
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return False

    def save_detections(self, records):
        if not records:
            return True
        try:
            now = self.local_time()
            with closing(self._connect()) as connection, connection:
                connection.executemany('''INSERT OR IGNORE INTO detections
                    (timestamp,object_class,tracking_id,confidence,camera_source,session_id,created_at)
                    VALUES (?,?,?,?,?,?,?)''',
                    [(now,r['object_class'],r['tracking_id'],r['confidence'],r['camera_source'],r['session_id'],now) for r in records])
            self.error = None
            return True
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return False

    def is_incident_deleted(self, event):
        with self._lock:
            if event['event_id'] in self._deleted_incidents:
                return True
            if self._master_deleted_before is None:
                return False
            moment = datetime.fromisoformat(event['timestamp'])
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=self.timezone)
            return moment <= self._master_deleted_before

    @contextmanager
    def incident_write_guard(self, event):
        """Serialize image capture + event storage against master deletion."""
        with self._lock:
            yield not self.is_incident_deleted(event)

    def incident_detection(self, session_id, track_id, camera):
        """Resolve the exact recorder-owned row when the incident is created."""
        rows = self._read('''SELECT id,session_id FROM detections
            WHERE session_id=? AND tracking_id=? AND object_class='person' AND camera_source=?''',
            (session_id, track_id, camera))
        return rows[0] if rows else None

    @staticmethod
    def _link_incident_detection(connection, incident_id, event):
        # Explicit numeric relationship; never infer old links from time/track ID.
        if type(event.get('detection_id')) is not int or not event.get('detection_session_id'):
            return
        connection.execute('''INSERT OR IGNORE INTO incident_detections(incident_id,detection_id)
            SELECT ?,id FROM detections WHERE id=? AND session_id=? AND tracking_id=?
            AND object_class='person' AND camera_source=?''',
            (incident_id, event['detection_id'], event['detection_session_id'], event['person_id'], event['camera']))

    def save_behaviour_event(self, event, confidence=None):
        # Serialize retries with record deletion so a queued old event cannot
        # reappear just after the user explicitly removed it.
        with self._lock:
            if self.is_incident_deleted(event):
                self._pending.pop(event['event_id'], None)
                return True  # Explicitly deleted incidents must never be resurrected.
            return self._save_behaviour_event(event, confidence)

    def _save_behaviour_event(self, event, confidence=None):
        """Upsert one stable incident UUID and its alert in one transaction."""
        try:
            names = behaviour_names(event.get('behaviours', event['event_type']))
            if not names:
                raise ValueError('Unsupported behaviour incident')
            with closing(self._connect()) as connection, connection:
                connection.execute('BEGIN IMMEDIATE')
                previous = connection.execute('SELECT * FROM behaviour_events WHERE event_id=?',
                                              (event['event_id'],)).fetchone()
                if previous is not None:
                    if (previous['session_id'], previous['tracking_id'], previous['camera_source']) != (
                            event['session_id'], event['person_id'], event['camera']):
                        raise ValueError('Incident identity does not match its original track/session/camera')
                    names = behaviour_names(behaviour_names(previous['event_type']) + names)
                label = ', '.join(names)
                ranks = {'Low': 0, 'Medium': 1, 'High': 2, 'Critical': 3}
                levels = [self.severity.get(name, 'Medium') for name in names]
                if previous is not None:
                    levels.append(previous['severity'])
                severity = max(levels, key=lambda value: ranks.get(value, 1))
                if previous is None:
                    connection.execute('''INSERT INTO behaviour_events
                        (event_id,session_id,event_type,tracking_id,timestamp,confidence,
                         dwell_time,movement_value,camera_source,severity,status,snapshot_path,created_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?,'New',?,?)''',
                        (event['event_id'], event['session_id'], label, event['person_id'],
                         self.local_time(event['timestamp']), confidence, event.get('dwell_duration'),
                         event.get('movement_speed'), event['camera'], severity,
                         event.get('snapshot_path'), self.local_time()))
                else:
                    def peak(old, new):
                        return old if new is None else new if old is None else max(old, new)
                    connection.execute('''UPDATE behaviour_events SET event_type=?,confidence=?,
                        dwell_time=?,movement_value=?,severity=?,snapshot_path=?,status=? WHERE id=?''',
                        (label, peak(previous['confidence'], confidence),
                         peak(previous['dwell_time'], event.get('dwell_duration')),
                         peak(previous['movement_value'], event.get('movement_speed')), severity,
                         event.get('snapshot_path') or previous['snapshot_path'],
                         'New' if label != previous['event_type'] else previous['status'], previous['id']))
                saved = connection.execute('SELECT id FROM behaviour_events WHERE event_id=?',
                                           (event['event_id'],)).fetchone()
                if previous is None and self.push_enqueue is not None:
                    self.push_enqueue(connection, saved['id'])
                self._link_incident_detection(connection, saved['id'], event)
                self._insert_alert(connection, saved['id'])
            self.error = None
            self._pending.pop(event['event_id'], None)
            return True
        except (sqlite3.Error, OSError, ValueError) as error:
            self._failed(error)
            if len(self._pending) < 1000 or event['event_id'] in self._pending:
                self._pending[event['event_id']] = (dict(event), confidence)
            else:
                LOGGER.error('SQLite retry queue full; incident could not be retained: %s', event['event_id'])
            return False

    def retry_pending_events(self):
        with self._lock:
            if not self._pending or monotonic() < self._retry_at:
                return
            self._retry_at = monotonic()+5
            pending = list(self._pending.values())[:10]
        for event, confidence in pending:
            with self._lock:
                if event['event_id'] not in self._pending:
                    continue
                if not self.save_behaviour_event(event, confidence):
                    break

    def _read(self, sql, parameters=()):
        try:
            with closing(self._connect()) as connection:
                rows = [dict(row) for row in connection.execute(sql, parameters)]
            self.error = None
            return rows
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return []

    def get_recent_events(self, limit=100):
        return self._read('SELECT * FROM behaviour_events ORDER BY id DESC LIMIT ?', (limit,))

    def get_all_events(self):
        return self._read('SELECT * FROM behaviour_events ORDER BY id DESC')

    def get_recent_detections(self, limit=100):
        return self._read('SELECT * FROM detections ORDER BY id DESC LIMIT ?', (limit,))

    def get_event_by_id(self, event_id):
        rows = self._read('SELECT * FROM behaviour_events WHERE id=?', (event_id,))
        return rows[0] if rows else None

    def incident_page(self, limit=50, offset=0):
        """Bounded master feed; alert deletion never hides a master incident."""
        try:
            with closing(self._connect()) as connection:
                rows = [dict(row) for row in connection.execute(
                    'SELECT * FROM behaviour_events WHERE ' + SUPPORTED_EVENTS_SQL +
                    ' ORDER BY timestamp DESC,id DESC LIMIT ? OFFSET ?', (limit + 1, offset))]
            return dict(rows=rows[:limit], has_more=len(rows) > limit)
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return None

    def incident_summary(self, now=None):
        """One snapshot for today's master count and the latest master incident."""
        start, end = self.report_bounds('today', now)
        try:
            with closing(self._connect()) as connection:
                connection.execute('BEGIN')
                count = connection.execute('SELECT COUNT(*) FROM behaviour_events WHERE ' +
                    SUPPORTED_EVENTS_SQL + ' AND timestamp>=? AND timestamp<?',
                    (start.isoformat(timespec='seconds'), end.isoformat(timespec='seconds'))).fetchone()[0]
                latest = connection.execute('SELECT * FROM behaviour_events WHERE ' +
                    SUPPORTED_EVENTS_SQL + ' ORDER BY timestamp DESC,id DESC LIMIT 1').fetchone()
            return dict(today=count, latest=dict(latest) if latest else None)
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return None

    def get_event_counts(self):
        rows = self._read('SELECT event_type,COUNT(*) AS total FROM behaviour_events GROUP BY event_type')
        return {name: sum(row['total'] for row in rows if name in behaviour_names(row['event_type']))
                for name in BEHAVIOUR_TYPES}

    def get_dashboard_statistics(self):
        """Shared saved-row counts; Dashboard confidence remains latest 100 observations."""
        try:
            with closing(self._connect()) as connection:
                connection.execute('BEGIN')
                summary = self._aggregate_statistics(connection, confidence_limit=100)
            self.error = None
            return summary
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return self._empty_statistics()

    @staticmethod
    def _empty_statistics():
        return dict(person_count=0, vehicle_count=0, detection_count=0,
                    abnormal_count=0, alert_count=0, new_count=0, latest_id=0,
                    average_confidence=None, intrusion_count=0, loitering_count=0,
                    movement_count=0, available=False)

    @staticmethod
    def _aggregate_statistics(connection, where='', parameters=(), confidence_limit=None):
        """The same aggregation rules serve Dashboard and date-filtered Reports."""
        counts = dict(connection.execute('''SELECT COUNT(*) AS detection_count,
            COUNT(CASE WHEN object_class='person' THEN 1 END) AS person_count,
            COUNT(CASE WHEN object_class IN ('car','motorcycle','bus','truck') THEN 1 END) AS vehicle_count
            FROM detections''' + where, parameters).fetchone())
        supported = (where + ' AND ' if where else ' WHERE ') + SUPPORTED_EVENTS_SQL
        groups = list(connection.execute(
            'SELECT event_type,COUNT(*) AS total FROM behaviour_events' + supported + ' GROUP BY event_type', parameters))
        events = {name: sum(row['total'] for row in groups if name in behaviour_names(row['event_type']))
                  for name in BEHAVIOUR_TYPES}
        counts.update(dict(connection.execute('''SELECT COUNT(*) AS alert_count,
            COUNT(CASE WHEN status='New' THEN 1 END) AS new_count, COALESCE(MAX(id),0) AS latest_id
            FROM alerts''' + where, parameters).fetchone()))
        # Confidence is a 0..1 object score. Ignore NULL, text, infinity and out-of-range values.
        limit = ' LIMIT 100' if confidence_limit == 100 else ''
        mean = connection.execute('''SELECT AVG(CASE WHEN typeof(confidence) IN ('integer','real')
            AND confidence BETWEEN 0 AND 1 THEN confidence END) FROM
            (SELECT confidence FROM detections''' + where + ' ORDER BY id DESC' + limit + ')', parameters).fetchone()[0]
        counts.update(intrusion_count=events.get('Intrusion', 0), loitering_count=events.get('Loitering', 0),
                      movement_count=events.get('Unusual Movement', 0), abnormal_count=sum(row['total'] for row in groups),
                      average_confidence=mean, available=True)
        return counts

    def report_bounds(self, period='all', now=None):
        """Shared local calendar boundaries for web reports and mobile counts."""
        if not isinstance(period, str) or period not in REPORT_PERIODS:
            raise ValueError('Choose All Time, Today, Last 7 Days or Last 30 Days.')
        moment = now or datetime.now(self.timezone)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=self.timezone)
        today = moment.astimezone(self.timezone).replace(hour=0, minute=0, second=0, microsecond=0)
        days = {'today': 1, '7days': 7, '30days': 30}.get(period)
        return (today - timedelta(days=days-1), today + timedelta(days=1)) if days else (None, None)

    def get_report_data(self, period='all', now=None):
        """One read transaction for all report cards, charts and recent incidents.

        Dates use the same local ISO timestamps written by local_time(). Last 7/30
        Days includes today plus the preceding 6/29 calendar days, not rolling hours.
        """
        start, end = self.report_bounds(period, now)
        today = end - timedelta(days=1) if end else None
        days = {'today': 1, '7days': 7, '30days': 30}.get(period)
        where = ' WHERE timestamp>=? AND timestamp<?' if start else ''
        parameters = (start.isoformat(timespec='seconds'), end.isoformat(timespec='seconds')) if start else ()
        supported = (where + ' AND ' if where else ' WHERE ') + SUPPORTED_EVENTS_SQL
        report = dict(period=period, label=REPORT_PERIODS[period], timezone=str(self.timezone),
                      start=start.date().isoformat() if start else None,
                      end=today.date().isoformat() if start else None,
                      summary=self._empty_statistics(), events={name: 0 for name in BEHAVIOUR_TYPES},
                      severity={name: 0 for name in ('High','Medium','Low')}, trend=[],
                      recent_incidents=[], available=False, has_data=False)
        try:
            with closing(self._connect()) as connection:
                connection.execute('BEGIN')
                summary = self._aggregate_statistics(connection, where, parameters)
                severity = {row['severity']: row['total'] for row in connection.execute(
                    'SELECT severity,COUNT(*) AS total FROM alerts' + where + ' GROUP BY severity', parameters)}
                trend = [dict(row) for row in connection.execute('''SELECT day,SUM(detections) AS detections,
                    SUM(events) AS events FROM (
                    SELECT substr(timestamp,1,10) AS day,COUNT(*) AS detections,0 AS events FROM detections'''
                    + where + ''' GROUP BY day UNION ALL
                    SELECT substr(timestamp,1,10) AS day,0 AS detections,COUNT(*) AS events FROM behaviour_events'''
                    + supported + ' GROUP BY day) GROUP BY day ORDER BY day', parameters + parameters)]
                incidents = [dict(row) for row in connection.execute(
                    'SELECT * FROM behaviour_events' + supported + ' ORDER BY timestamp DESC,id DESC LIMIT 20', parameters)]
            if days:
                buckets = {row['day']: row for row in trend}
                trend = [buckets.get((start + timedelta(days=offset)).date().isoformat(),
                                    dict(day=(start + timedelta(days=offset)).date().isoformat(), detections=0, events=0))
                         for offset in range(days)]
            report.update(summary=summary,
                          events=dict(zip(BEHAVIOUR_TYPES, (summary['intrusion_count'], summary['loitering_count'], summary['movement_count']))),
                          severity={name: severity.get(name, 0) for name in ('High','Medium','Low')},
                          trend=trend, recent_incidents=incidents, available=True,
                          has_data=bool(summary['detection_count'] or summary['abnormal_count'] or summary['alert_count']))
            self.error = None
            return report
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return report

    def get_activity_counts(self, now=None):
        """Six hourly buckets in the database's local timezone, including this hour."""
        now = (now or datetime.now(self.timezone)).astimezone(self.timezone)
        start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=5)
        hours = [dict(hour=(start + timedelta(hours=offset)).strftime('%H:%M'),
                      key=(start + timedelta(hours=offset)).isoformat()[:13],
                      humans=0, vehicles=0, abnormal=0) for offset in range(6)]
        # UNION ALL keeps detections and behaviours independent (no multiplying joins).
        rows = self._read('''SELECT hour, SUM(humans) AS humans, SUM(vehicles) AS vehicles,
                SUM(abnormal) AS abnormal FROM (
            SELECT substr(timestamp,1,13) AS hour,
                COUNT(CASE WHEN object_class='person' THEN 1 END) AS humans,
                COUNT(CASE WHEN object_class IN ('car','motorcycle','bus','truck') THEN 1 END) AS vehicles,
                0 AS abnormal FROM detections WHERE timestamp>=? AND timestamp<=? GROUP BY hour
            UNION ALL
            SELECT substr(timestamp,1,13) AS hour, 0 AS humans, 0 AS vehicles,
                COUNT(*) AS abnormal FROM behaviour_events WHERE timestamp>=? AND timestamp<=?
                AND ''' + SUPPORTED_EVENTS_SQL + ''' GROUP BY hour
            ) GROUP BY hour''', (start.isoformat(timespec='seconds'), now.isoformat(timespec='seconds'),
                                start.isoformat(timespec='seconds'), now.isoformat(timespec='seconds')))
        available = self.error is None
        buckets = {row['hour']: row for row in rows}
        for hour in hours:
            if hour['key'] in buckets:
                row = buckets[hour['key']]
                hour.update({key: row[key] for key in ('humans', 'vehicles', 'abnormal')})
        return dict(hours=hours, available=available, timezone=str(self.timezone),
                    has_data=any(hour[key] for hour in hours for key in ('humans', 'vehicles', 'abnormal')))

    def _insert_alert(self, connection, event_id):
        """One alert per incident; updates keep its ID and first timestamp."""
        event = connection.execute('SELECT * FROM behaviour_events WHERE id=?', (event_id,)).fetchone()
        if event is not None and event['event_id'] in self._dismissed_alerts:
            return None
        names = behaviour_names(event['event_type']) if event is not None else []
        if not names:
            return None
        message = 'Detected behaviours: ' + ' • '.join(names) + '.'
        connection.execute('''INSERT INTO alerts
            (event_id,event_type,tracking_id,timestamp,camera_source,severity,message,status,snapshot_path,created_at)
            VALUES (?,?,?,?,?,?,?,'New',?,?)
            ON CONFLICT(event_id) DO UPDATE SET
                status=CASE WHEN alerts.event_type!=excluded.event_type THEN 'New' ELSE alerts.status END,
                event_type=excluded.event_type,severity=excluded.severity,
                message=excluded.message,snapshot_path=excluded.snapshot_path''',
            (event['id'], event['event_type'], event['tracking_id'], event['timestamp'],
             event['camera_source'], event['severity'], message, event['snapshot_path'], self.local_time()))
        return connection.execute('SELECT id FROM alerts WHERE event_id=?', (event_id,)).fetchone()['id']

    def create_alert(self, event_id):
        """Idempotent helper for an existing numeric behaviour-event ID."""
        try:
            with closing(self._connect()) as connection, connection:
                alert_id = self._insert_alert(connection, event_id)
            self.error = None
            return alert_id
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return None

    def get_alerts(self, limit=100):
        return self._read(ALERT_SELECT + ' ORDER BY a.id DESC LIMIT ?', (limit,))

    def get_recent_alerts(self, limit=5):
        return self.get_alerts(limit)

    def get_alert_by_id(self, alert_id):
        rows = self._read(ALERT_SELECT + ' WHERE a.id=?', (alert_id,))
        return rows[0] if rows else None

    def get_alert_summary(self):
        rows = self._read(ALERT_SUMMARY)
        return rows[0] if rows else None

    def get_new_alert_count(self):
        summary = self.get_alert_summary()
        return summary['new_count'] if summary is not None else None

    def get_alert_state(self, after_id=None, limit=100):
        """One read snapshot; ascending cursor batches cannot skip a burst of alerts."""
        try:
            with closing(self._connect()) as connection:
                connection.execute('BEGIN')
                summary = dict(connection.execute(ALERT_SUMMARY).fetchone())
                alerts = [dict(row) for row in connection.execute(
                    ALERT_SELECT + ' ORDER BY a.id DESC LIMIT ?', (limit,))]
                new_alerts = ([] if after_id is None else [dict(row) for row in connection.execute(
                    ALERT_SELECT + ' WHERE a.id>? ORDER BY a.id ASC LIMIT 100', (after_id,))])
            self.error = None
            cursor = summary['latest_id'] if after_id is None else new_alerts[-1]['id'] if new_alerts else after_id
            return dict(summary, alerts=alerts, new_alerts=new_alerts, next_cursor=cursor)
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return None

    def mark_alert_reviewed(self, alert_id):
        try:
            with closing(self._connect()) as connection, connection:
                result = connection.execute("UPDATE alerts SET status='Reviewed' WHERE id=?", (alert_id,))
                if result.rowcount:
                    connection.execute("""UPDATE behaviour_events SET status='Reviewed'
                        WHERE id=(SELECT event_id FROM alerts WHERE id=?)""", (alert_id,))
            self.error = None
            return result.rowcount > 0
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return False

    def mark_incident_reviewed(self, incident_id):
        """Same review state as laptop Alerts, including masters with no alert.

        Never recreate a deleted alert. New combined behaviours may reopen the
        existing incident through the normal event upsert, just as on the laptop.
        None means storage failure; False means the incident no longer exists.
        """
        try:
            with self._lock, closing(self._connect()) as connection, connection:
                result = connection.execute("UPDATE behaviour_events SET status='Reviewed' WHERE id=?",
                                            (incident_id,))
                if result.rowcount:
                    connection.execute("UPDATE alerts SET status='Reviewed' WHERE event_id=?", (incident_id,))
            return result.rowcount > 0
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return None

    def _remove_unused_evidence(self, paths):
        if self.snapshots is None or not paths:
            return
        pending = {event.get('snapshot_path') for event, _ in self._pending.values()}
        try:
            with closing(self._connect()) as connection:
                for path in paths - pending:
                    referenced = connection.execute('''SELECT 1 FROM behaviour_events WHERE snapshot_path=?
                        UNION ALL SELECT 1 FROM alerts WHERE snapshot_path=? LIMIT 1''', (path, path)).fetchone()
                    if referenced is None:
                        self.snapshots.remove(path)
        except Exception as error:
            # Deletion already committed; preserve files if reference checks fail.
            LOGGER.warning('Evidence cleanup skipped safely: %s', error)

    def _delete_records(self, kind, ids=None):
        """Only master event deletion cascades to owned child records and evidence."""
        tables = {'detections': 'detections', 'alerts': 'alerts', 'events': 'behaviour_events'}
        if kind not in tables:
            raise ValueError('Unknown record collection.')
        if ids is not None:
            if (not isinstance(ids, (list, tuple)) or len(ids) > 5000
                    or any(type(value) is not int or not 0 < value < 2**63 for value in ids)):
                raise ValueError('Use up to 5000 positive integer record IDs.')
            ids = list(dict.fromkeys(ids))
            if not ids:
                return dict(deleted=0, linked_alerts_deleted=0)
        try:
            deleted = linked = linked_detections = 0
            with self._lock:
                removed_events = set()
                dismissed_alerts = set()
                evidence_paths = set()
                detection_ids = set()
                cutoff = datetime.now(self.timezone)

                def evidence(path, owner):
                    if self.snapshots is not None and self.snapshots.belongs_to(path, owner):
                        evidence_paths.add(path)

                with closing(self._connect()) as connection, connection:
                    connection.execute('BEGIN IMMEDIATE')
                    batches = [None] if ids is None else [ids[offset:offset+500] for offset in range(0, len(ids), 500)]
                    for batch in batches:
                        clause = '' if batch is None else ' WHERE id IN (' + ','.join('?' for _ in batch) + ')'
                        parameters = batch or ()
                        if kind == 'events':
                            masters = list(connection.execute(
                                'SELECT event_id,snapshot_path FROM behaviour_events' + clause, parameters))
                            for row in masters:
                                removed_events.add(row['event_id'])
                                evidence(row['snapshot_path'], row['event_id'])
                            for row in connection.execute('''SELECT a.snapshot_path,e.event_id FROM alerts a
                                JOIN behaviour_events e ON e.id=a.event_id
                                WHERE e.id IN (SELECT id FROM behaviour_events''' + clause + ')', parameters):
                                evidence(row['snapshot_path'], row['event_id'])
                            detection_ids.update(row[0] for row in connection.execute(
                                'SELECT detection_id FROM incident_detections WHERE incident_id IN '
                                '(SELECT id FROM behaviour_events' + clause + ')', parameters))
                            linked += connection.execute(
                                'DELETE FROM alerts WHERE event_id IN (SELECT id FROM behaviour_events' + clause + ')',
                                parameters).rowcount
                        elif kind == 'alerts':
                            dismissed_alerts.update(row[0] for row in connection.execute(
                                'SELECT event_id FROM behaviour_events WHERE id IN '
                                '(SELECT event_id FROM alerts' + clause + ')', parameters))
                        deleted += connection.execute('DELETE FROM ' + tables[kind] + clause, parameters).rowcount
                    # FK cascades remove link rows. Delete observations only when no
                    # surviving incident owns them; ordinary/unrelated detections stay.
                    candidates = list(detection_ids)
                    for offset in range(0, len(candidates), 500):
                        batch = candidates[offset:offset+500]
                        linked_detections += connection.execute('DELETE FROM detections WHERE id IN ('
                            + ','.join('?' for _ in batch) + ') AND NOT EXISTS '
                            '(SELECT 1 FROM incident_detections WHERE detection_id=detections.id)', batch).rowcount
                # Only publish deletion guards/discard retries after successful commit.
                self._dismissed_alerts.update(dismissed_alerts)
                if kind == 'events':
                    if ids is None:
                        self._master_deleted_before = cutoff
                        for event, _ in self._pending.values():
                            removed_events.add(event['event_id'])
                            evidence(event.get('snapshot_path'), event['event_id'])
                        self._pending.clear()
                    else:
                        for event_id in removed_events:
                            self._pending.pop(event_id, None)
                    self._deleted_incidents.update(removed_events)
                    # Alert/Detection deletion must NEVER invoke physical file removal.
                    self._remove_unused_evidence(evidence_paths)
            self.error = None
            result = dict(deleted=deleted, linked_alerts_deleted=linked)
            if linked_detections:
                result['linked_detections_deleted'] = linked_detections
            return result
        except (sqlite3.Error, OSError) as error:
            self._failed(error)
            return None

    def delete_detection(self, record_id):
        return self.delete_detections([record_id])

    def _delete_selected(self, kind, ids):
        if not isinstance(ids, (list, tuple)):
            raise ValueError('Selected IDs must be a list; use Delete All explicitly to clear a collection.')
        return self._delete_records(kind, ids)

    def delete_detections(self, ids):
        return self._delete_selected('detections', ids)

    def delete_all_detections(self):
        return self._delete_records('detections')

    def delete_alert(self, record_id):
        return self.delete_alerts([record_id])

    def delete_alerts(self, ids):
        return self._delete_selected('alerts', ids)

    def delete_all_alerts(self):
        return self._delete_records('alerts')

    def delete_event(self, record_id):
        return self.delete_events([record_id])

    def delete_events(self, ids):
        return self._delete_selected('events', ids)

    def delete_all_events(self):
        return self._delete_records('events')

    def status(self):
        with self._lock:
            message = self.error or ('Behaviour events awaiting database retry.' if self._pending else None)
            return {'database':'error' if message else 'connected', 'database_message':message,
                    'database_pending_events':len(self._pending)}


class DetectionRecorder:
    """One capture sequence; cache successful inserts to avoid per-frame writes."""
    def __init__(self, database, source):
        self.database, self.source = database, source
        self.reset()

    def reset(self):
        self.session_id = uuid4().hex
        self.seen = OrderedDict()
        self.retry_at = 0

    def incident_detection(self, track_id):
        return self.database.incident_detection(self.session_id, track_id, self.source)

    def record(self, result):
        self.database.retry_pending_events()
        if monotonic() < self.retry_at:
            return
        names = {0:'person',2:'car',3:'motorcycle',5:'bus',7:'truck'}
        records = []
        keys = set()
        for box in result.boxes:
            values = detection_values(box)
            identity = tracking_id(box)
            if values is None or values[0] not in names or identity is None:
                continue
            cls, _, confidence = values
            key = (identity, names[cls])
            if key in self.seen:
                self.seen.move_to_end(key)
                continue
            if key in keys:
                continue
            keys.add(key)
            records.append(dict(tracking_id=key[0],object_class=key[1],confidence=confidence,
                                camera_source=self.source,session_id=self.session_id))
        if records:
            if self.database.save_detections(records):
                self.seen.update((key, None) for key in keys)
                while len(self.seen) > DETECTION_CACHE_LIMIT:
                    self.seen.popitem(last=False)
                # The SQL UNIQUE key still prevents duplicates after cache eviction.
            else:
                self.retry_at = monotonic()+5  # Do not stall every frame on an unavailable disk.
