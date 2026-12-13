"""Manual-only pairing tests: temporary DB, independent Flask app, no camera/AI."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from flask import Flask

from mobile_api import register_mobile_api
from mobile_pairing import PairingError, PairingStore, digest


class MobilePairingTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'pairing.db'
        self.store = PairingStore(self.path, 'Test Laptop')
        self.store.initialize()
        self.app = Flask(__name__)
        register_mobile_api(self.app, self.store)
        self.client = self.app.test_client()

    def request(self, code, name='Test Phone', platform='ios'):
        return dict(pairing_code=code, device_name=name, platform=platform)

    def test_all_laptop_controls_reject_cross_site_and_rebinding(self):
        reached = []
        self.app.add_url_rule('/api/monitoring/stop', 'audit_control',
                              lambda: reached.append(True) or {'ok': True}, methods=['POST'])
        for headers, base in [({'Origin': 'https://untrusted.invalid'}, 'http://localhost'),
                              ({'Sec-Fetch-Site': 'cross-site'}, 'http://localhost'),
                              ({}, 'http://untrusted.invalid')]:
            self.assertEqual(self.client.post('/api/monitoring/stop', headers=headers,
                                             base_url=base).status_code, 403)
        self.assertEqual(reached, [])
        self.assertEqual(self.client.post('/api/monitoring/stop').status_code, 200)

    def test_code_hash_single_use_and_distinct_permanent_credential(self):
        code = self.store.generate()['pairing_code']
        self.assertRegex(code, r'^VG-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$')
        with self.store.connection() as connection:
            row = connection.execute('SELECT * FROM pairing_tokens').fetchone()
            self.assertEqual(row['token_hash'], digest(code))
            self.assertNotIn(code, str(dict(row)))
        result = self.store.pair(self.request(code))
        self.assertNotEqual(code, result['device_credential'])
        authenticated = self.store.authenticate(result['device_credential'])
        self.assertEqual(authenticated['device']['device_id'], result['device']['device_id'])
        with self.assertRaises(PairingError) as rejected:
            self.store.pair(self.request(code))
        self.assertEqual(rejected.exception.code, 'used_code')
        self.assertNotIn('credential_hash', result['device'])
        self.assertNotIn('device_credential', authenticated)

    def test_expiry_replacement_multiple_devices_and_stable_identity(self):
        with patch('mobile_pairing.time', return_value=1000):
            code = self.store.generate()['pairing_code']
        with patch('mobile_pairing.time', return_value=1301):
            with self.assertRaises(PairingError) as rejected:
                self.store.pair(self.request(code))
            self.assertEqual(rejected.exception.code, 'expired_code')
        old = self.store.generate()['pairing_code']
        current = self.store.generate()['pairing_code']
        with self.assertRaises(PairingError) as rejected:
            self.store.pair(self.request(old))
        self.assertEqual(rejected.exception.code, 'invalidated_code')
        first = self.store.pair(self.request(current))
        second = self.store.pair(self.request(self.store.generate()['pairing_code'], 'Android Phone', 'android'))
        self.assertNotEqual(first['device']['device_id'], second['device']['device_id'])
        self.assertEqual(self.store.overview()['connected_devices'], 2)
        before = self.store.overview()['system']['system_id']
        self.store.initialize()
        self.assertEqual(self.store.overview()['system']['system_id'], before)

    def test_one_code_cannot_register_two_concurrent_devices(self):
        code = self.store.generate()['pairing_code']
        def attempt():
            try:
                self.store.pair(self.request(code))
                return 'paired'
            except PairingError as error:
                return error.code
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: attempt(), range(2)))
        self.assertCountEqual(outcomes, ['paired', 'used_code'])
        self.assertEqual(self.store.overview()['connected_devices'], 1)

    def test_lan_pair_auth_revoke_and_web_boundary(self):
        generated = self.client.post('/api/mobile/pairing/generate', json={})
        self.assertEqual(generated.status_code, 200)
        remote = {'REMOTE_ADDR':'192.168.1.10'}
        paired = self.client.post('/api/mobile/pair', json=self.request(generated.json['pairing_code']), environ_overrides=remote)
        self.assertEqual(paired.status_code, 200)
        token = paired.json['device_credential']
        headers = {'Authorization':'Bearer ' + token}
        self.assertEqual(self.client.get('/api/mobile/connection', headers=headers, environ_overrides=remote).status_code, 200)
        self.assertEqual(self.client.get('/api/mobile/devices', environ_overrides=remote).status_code, 403)
        self.assertEqual(self.client.get('/api/status', environ_overrides=remote).status_code, 403)
        self.assertEqual(self.client.post('/api/mobile/pairing/generate', json={}, headers={'Origin':'https://example.invalid'}).status_code, 403)
        self.assertEqual(self.client.post('/api/mobile/pairing/generate', json={}, base_url='http://untrusted.invalid').status_code, 403)
        device_id = paired.json['device']['device_id']
        self.assertEqual(self.client.post('/api/mobile/devices/' + device_id + '/revoke', json={}).status_code, 200)
        self.assertEqual(self.client.get('/api/mobile/connection', headers=headers, environ_overrides=remote).status_code, 401)
        self.assertEqual(self.store.overview()['connected_devices'], 0)

    def test_invalid_requests_rate_limit_missing_schema_and_self_disconnect(self):
        for _ in range(5):
            self.assertEqual(self.client.post('/api/mobile/pair', json=self.request('VG-AAAA-AAAA')).status_code, 400)
        response = self.client.post('/api/mobile/pair', json=self.request('VG-AAAA-AAAA'))
        self.assertEqual(response.status_code, 429)
        self.assertIn('Retry-After', response.headers)
        self.assertEqual(self.client.post('/api/mobile/pairing/generate', json={'unexpected':True}).status_code, 400)
        result = self.store.pair(self.request(self.store.generate()['pairing_code']))
        headers = {'Authorization':'Bearer ' + result['device_credential']}
        self.assertEqual(self.client.post('/api/mobile/disconnect', json={}, headers=headers).status_code, 200)
        self.assertEqual(self.client.get('/api/mobile/connection', headers=headers).status_code, 401)
        missing = PairingStore(Path(self.temp.name) / 'not_initialized.db')
        with self.assertRaises(PairingError) as rejected:
            missing.overview()
        self.assertEqual(rejected.exception.status, 503)
        self.assertFalse(missing.path.exists())


if __name__ == '__main__':
    unittest.main()
