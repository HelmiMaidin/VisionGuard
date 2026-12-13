"""Disposable evidence/HTTP fixtures only; no real camera or live incident writes."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import sqlite3
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from flask import Flask

from database import Database
from evidence_enhancement import enhance, sharpness
from mobile_api import register_mobile_api
from mobile_incidents import MobileIncidents
from mobile_pairing import PairingStore
from snapshot_store import SnapshotStore


class EnhancementTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = SnapshotStore(self.root / 'static')
        self.db = Database(self.root / 'db', snapshots=self.store)
        self.random = np.random.default_rng(14).integers(0, 256, (240, 320, 3), dtype=np.uint8)
        self.mild = cv2.GaussianBlur(self.random, (0, 0), 1.3)

    def event(self, image=None):
        event = dict(event_id=uuid4().hex, session_id='fixture', event_type='Intrusion',
                     person_id=7, camera='Disposable fixture', timestamp=datetime.now(timezone.utc).isoformat())
        event['snapshot_path'] = self.store.capture(self.mild if image is None else image, event)
        self.assertTrue(self.db.save_behaviour_event(event, .9))
        return event, self.db.get_recent_events(1)[0]

    def client(self):
        pairing = PairingStore(self.db.path); pairing.initialize()
        result = pairing.pair(dict(pairing_code=pairing.generate()['pairing_code'], device_name='Fixture', platform='android'))
        self.headers = {'Authorization': 'Bearer ' + result['device_credential']}
        self.service = MobileIncidents(self.db, self.store, lambda: {}, lambda: {})
        app = Flask(__name__)
        register_mobile_api(app, pairing, self.service)
        return app.test_client()

    def test_sharp_and_severely_blurred_are_not_artificially_enhanced(self):
        for image in (self.random, np.zeros_like(self.random), cv2.GaussianBlur(self.random, (0,0), 4)):
            before = image.copy()
            derived, note = enhance(image)
            self.assertIsNone(derived)
            np.testing.assert_array_equal(before, image)
            self.assertTrue(note)
        self.assertIn('cannot reliably', enhance(np.zeros_like(self.random))[1])

    def test_mild_blur_has_valid_full_resolution_jpeg_and_original_is_unchanged(self):
        event, _ = self.event()
        path = self.store.resolve(event['snapshot_path'])
        original = path.read_bytes()
        derived = self.store.enhanced(event['snapshot_path'])
        self.assertIsNotNone(derived)
        image = cv2.imread(str(derived))
        self.assertEqual(image.shape, self.mild.shape)
        self.assertGreater(sharpness(image), sharpness(cv2.imread(str(path))))
        self.store.create_enhanced(event['snapshot_path'])
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(len(list(self.store.folder.glob('*_enhanced.jpg'))), 1)
        self.assertEqual(len(list(self.store.folder.glob('*.jpg'))), 2)

    def test_sharp_primary_has_no_derivative_and_legacy_is_readable(self):
        event, row = self.event(self.random)
        self.assertIsNone(self.store.enhanced(event['snapshot_path']))
        service = MobileIncidents(self.db, self.store, lambda: {}, lambda: {})
        payload = service.payload(row)
        self.assertTrue(payload['has_evidence'])
        self.assertFalse(payload['has_enhanced_evidence'])

    def test_safe_paths_and_incident_ownership_for_both_versions(self):
        event, _ = self.event()
        reference = event['snapshot_path'][:-4] + '_enhanced.jpg'
        self.assertTrue(self.store.belongs_to(reference, event['event_id']))
        self.assertFalse(self.store.belongs_to(reference, uuid4().hex))
        for bad in ('../outside.jpg', '/etc/passwd', 'event_snapshots/../outside.jpg', reference + '/x', reference + '?x'):
            self.assertIsNone(self.store.resolve(bad))
        self.assertIsNone(self.store.enhanced(reference))  # no derivative-of-derivative

    def test_symlink_derivative_and_symlink_original_are_not_served_or_overwritten(self):
        event, _ = self.event()
        derivative = self.store.enhanced(event['snapshot_path'])
        derivative.unlink()
        outside = self.root / 'outside.jpg'; outside.write_bytes(b'private')
        derivative.symlink_to(outside)
        self.assertIsNone(self.store.enhanced(event['snapshot_path']))
        self.assertIsNone(self.store.create_enhanced(event['snapshot_path']))
        self.assertEqual(outside.read_bytes(), b'private')

    def test_missing_derivative_and_invalid_variant_are_clear_authenticated_errors(self):
        event, row = self.event(); client = self.client()
        path = f"/api/mobile/incidents/{row['id']}/evidence"
        self.assertEqual(client.get(path+'?variant=enhanced').status_code, 401)
        response = client.get(path+'?variant=enhanced', headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, 'image/jpeg')
        response.close()
        self.store.enhanced(event['snapshot_path']).unlink()
        self.assertEqual(client.get(path+'?variant=enhanced', headers=self.headers).status_code, 404)
        for suffix in ('?variant=../x', '?variant=enhanced&variant=original', '?other=x'):
            self.assertEqual(client.get(path+suffix, headers=self.headers).status_code, 400)
        self.assertEqual(client.get(path, headers=self.headers).status_code, 200)

    def test_another_incidents_reference_cannot_expose_either_version(self):
        _, row = self.event(); client = self.client()
        wrong = dict(row, event_id=uuid4().hex)
        self.assertIsNone(self.service.evidence(wrong))
        self.assertIsNone(self.service.evidence(wrong, enhanced=True))

    def test_alert_deletion_keeps_both_and_master_deletion_cleans_both(self):
        event, row = self.event()
        original = self.store.resolve(event['snapshot_path'])
        derivative = self.store.enhanced(event['snapshot_path'])
        self.db.delete_alerts([self.db.get_alerts()[0]['id']])
        self.assertTrue(original.exists() and derivative.exists())
        self.db.delete_events([row['id']])
        self.assertFalse(original.exists() or derivative.exists())
        with sqlite3.connect(self.db.path) as c:
            self.assertEqual(c.execute('pragma integrity_check').fetchone()[0], 'ok')
            self.assertEqual(c.execute('pragma foreign_key_check').fetchall(), [])

    def test_enhancement_failure_preserves_original_and_real_frame_replacement_drops_stale_copy(self):
        event, _ = self.event(); original = self.store.resolve(event['snapshot_path'])
        before = original.read_bytes()
        with patch('evidence_enhancement.enhance', side_effect=RuntimeError('fixture')):
            self.assertIsNone(self.store.create_enhanced(event['snapshot_path']))
        self.assertEqual(before, original.read_bytes())
        self.store.create_enhanced(event['snapshot_path'])
        self.store.capture(self.random, event, replace=True)  # existing better REAL frame policy
        self.assertIsNone(self.store.enhanced(event['snapshot_path']))

    def test_orphan_derivative_is_not_retrievable_without_original(self):
        event, row = self.event()
        reference = event['snapshot_path'][:-4] + '_enhanced.jpg'
        disk_path = self.store.folder / Path(reference).name
        self.store.resolve(event['snapshot_path']).unlink()
        self.assertIsNone(self.store.resolve(reference))
        self.db.delete_events([row['id']])
        self.assertFalse(disk_path.exists())


if __name__ == '__main__':
    unittest.main()
