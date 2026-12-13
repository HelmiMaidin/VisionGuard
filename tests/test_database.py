"""SQLite persistence, deduplication, threading, failure isolation, and pages."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import numpy as np
from ultralytics.engine.results import Results

from app import app, detector
from behaviour_detector import IntrusionManager
from database import Database, DetectionRecorder


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'data'/'test.db'
        self.db = Database(self.path)
        self.image = np.zeros((480,1280,3),dtype=np.uint8)

    def event(self, kind='Intrusion'):
        return dict(event_id=uuid4().hex,session_id='test',event_type=kind,person_id=1,
                    timestamp='2026-10-26T16:30:00+00:00',camera='Test Camera',status='active')

    def result(self,x=200,cls=0,tracked=True):
        row=[x,30,x+50,400,1,.91,cls] if tracked else [x,30,x+50,400,.91,cls]
        return Results(self.image,path='',names={0:'person',2:'car'},boxes=np.array([row],dtype=np.float32))

    def test_creation_idempotence_timestamp_optional_fields_and_read_helpers(self):
        self.assertTrue(self.path.exists())
        self.assertTrue(self.db.initialize())
        for kind in ('Intrusion','Loitering','Unusual Movement'):
            event=self.event(kind)
            if kind=='Loitering':event['dwell_duration']=10.4
            if kind=='Unusual Movement':event['movement_speed']=420
            for _ in range(10):self.assertTrue(self.db.save_behaviour_event(event,.91))
        rows=self.db.get_all_events()
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0]['timestamp'],'2026-10-27T00:30:00+08:00')
        self.assertEqual(rows[0]['movement_value'],420)
        self.assertEqual(rows[1]['dwell_time'],10.4)
        self.assertIsNone(rows[2]['dwell_time'])
        self.assertTrue(all(row['status']=='New' and row['snapshot_path'] is None for row in rows))
        self.assertEqual(rows[2]['severity'],'High')
        self.assertEqual(len(self.db.get_recent_events(2)),2)
        self.assertEqual(self.db.get_event_by_id(rows[0]['id']),rows[0])
        self.assertIsNone(self.db.get_event_by_id(-1))
        self.assertEqual(self.db.get_event_counts(),{'Intrusion':1,'Loitering':1,'Unusual Movement':1})

    def test_detection_once_per_track_sequence_and_no_writes_for_repeated_frames(self):
        recorder=DetectionRecorder(self.db,'Test Camera')
        with patch.object(self.db,'save_detections',wraps=self.db.save_detections) as save:
            for _ in range(100):recorder.record(self.result())
            self.assertEqual(save.call_count,1)
        recorder.record(self.result(cls=2))
        recorder.record(self.result(tracked=False))
        self.assertEqual(len(self.db.get_recent_detections()),2)
        recorder.reset();recorder.record(self.result())
        self.assertEqual(len(self.db.get_recent_detections()),3)
        self.assertTrue(all(r['camera_source']=='Test Camera' for r in self.db.get_recent_detections()))

    def test_all_three_real_rule_triggers_are_saved_once_and_new_episodes_saved(self):
        manager=IntrusionManager((0,0,1,1),loitering_threshold=.3,movement_threshold=300,database=self.db)
        session=manager.new_session('Test Camera')
        now=0
        session.movement.clock=session.loitering.clock=lambda:now
        manager.start_monitoring()
        for step in range(15):
            now=step*.1
            session.annotate(self.image,self.result(x=100+40*step))
        self.assertEqual(self.db.get_event_counts(),{'Intrusion':1,'Loitering':1,'Unusual Movement':1})
        self.assertTrue(all(abs(r['confidence']-.91)<.001 for r in self.db.get_all_events()))
        # Runtime resolution never overwrites review status New.
        manager.stop_monitoring()
        self.assertTrue(all(r['status']=='New' for r in self.db.get_all_events()))
        manager.start_monitoring();now=2
        session.annotate(self.image,self.result())
        self.assertEqual(self.db.get_event_counts()['Intrusion'],2)
        manager.close_session(session)

    def test_reopen_and_separate_process_flask_page_retain_records(self):
        self.db.save_behaviour_event(self.event())
        reopened=Database(self.path)
        self.assertEqual(reopened.get_event_counts(),{'Intrusion':1, 'Loitering':0, 'Unusual Movement':0})
        code="""import json,sys
from pathlib import Path
import mobile_config
mobile_config.DATABASE_PATH=Path(sys.argv[1])
import app as web
from database import Database
web.database=Database(sys.argv[1])
with web.app.test_client() as client:
    response=client.get('/history')
    assert response.status_code==200 and b'Test Camera' in response.data
print(json.dumps(web.database.get_event_counts()))
"""
        result=subprocess.run([sys.executable,'-c',code,str(self.path)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(result.stdout),{'Intrusion':1, 'Loitering':0, 'Unusual Movement':0})

    def test_concurrent_read_write_connections_and_idempotence(self):
        def work(_):
            event=self.event()
            self.assertTrue(self.db.save_behaviour_event(event))
            self.assertTrue(self.db.save_behaviour_event(event))
            self.db.get_recent_events()
        with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(work,range(20)))
        self.assertEqual(len(self.db.get_all_events()),20)

    def test_failure_read_error_retry_and_video_behaviour_survives(self):
        event=self.event()
        with patch.object(self.db,'_connect',side_effect=sqlite3.OperationalError('test disk unavailable')):
            with self.assertLogs('database',level='WARNING'):
                self.assertFalse(self.db.save_behaviour_event(event))
            self.assertEqual(self.db.get_recent_events(),[])
            self.assertEqual(self.db.status()['database'],'error')
            self.assertEqual(self.db.status()['database_pending_events'],1)
            with patch('app.database',self.db),app.test_client() as client:
                self.assertIn('Database unavailable',client.get('/history').text)
                self.assertEqual(client.get('/api/status').json['database'],'error')
        self.db.retry_pending_events()
        self.assertEqual(self.db.get_event_counts(),{'Intrusion':1, 'Loitering':0, 'Unusual Movement':0})
        self.assertEqual(self.db.status()['database_pending_events'],0)
        manager=IntrusionManager((0,0,1,1),database=self.db)
        session=manager.new_session('Test Camera');manager.start_monitoring()
        with patch.object(self.db,'save_behaviour_event',side_effect=RuntimeError('unexpected storage error')):
            with self.assertLogs('behaviour_detector',level='WARNING'):
                output,ids=session.annotate(self.image,self.result())
        self.assertEqual(ids,{1})
        self.assertIsNone(session.error)
        self.assertEqual(output.shape,self.image.shape)

    def test_sqlite_pages_have_actual_rows_no_demo_populators_and_escape_source(self):
        event=self.event();event['camera']='<script>alert(1)</script>'
        self.db.save_behaviour_event(event,.91)
        DetectionRecorder(self.db,'Stored Camera').record(self.result())
        with patch('app.database',self.db),app.test_client() as client:
            history=client.get('/history').text
            self.assertIn('data-record-kind="Intrusion"',history)
            self.assertIn('&lt;script&gt;',history)
            self.assertNotIn('id="event-rows"',history)
            self.assertNotIn('id="detection-rows"',client.get('/detections').text)
            self.assertIn('Stored Camera',client.get('/detections').text)
            self.assertIn('91.0%',history)
            self.assertEqual(client.get('/api/status').json['database'],'connected')

    def test_real_yolo_and_tracker_store_people_and_vehicle_and_stream_survives_db_outage(self):
        import cv2
        from ultralytics.utils import ASSETS
        from tracker import TrackingSession
        image=cv2.resize(cv2.imread(str(ASSETS/'bus.jpg')),(608,800))
        tracker=TrackingSession()
        recorder=DetectionRecorder(self.db,'YOLO fixture')
        try:
            for _ in range(4):detector.annotate(image.copy(),tracker=tracker,detection_recorder=recorder)
            rows=self.db.get_recent_detections()
            self.assertIn('person',{r['object_class'] for r in rows})
            self.assertIn('bus',{r['object_class'] for r in rows})
            count=len(rows)
            detector.annotate(image.copy(),tracker=tracker,detection_recorder=recorder)
            self.assertEqual(len(self.db.get_recent_detections()),count)
            recorder.reset()
            with patch.object(self.db,'_connect',side_effect=sqlite3.OperationalError('disk unavailable')):
                with self.assertLogs('database',level='WARNING'):
                    output=detector.annotate(image.copy(),tracker=tracker,detection_recorder=recorder)
            self.assertEqual(output.shape,image.shape)
            self.assertIsNone(tracker.error)
        finally:tracker.close()


if __name__=='__main__':unittest.main()
