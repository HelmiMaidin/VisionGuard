"""QR invitation security; disposable stores only, no camera or live records."""
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import unittest
from uuid import uuid4

from mobile_pairing import PairingError
from mobile_qr import address, invitation, parse_invitation, qr_image
import test_mobile_pairing as baseline


class MobileQrTests(unittest.TestCase):
    def setUp(self):
        baseline.MobilePairingTests.setUp(self)
        self.base = 'http://192.168.1.20:5050'
        self.attempt = 0

    def generate(self):
        response = self.client.post('/api/mobile/pairing/generate', json={'address':self.base})
        self.assertEqual(response.status_code, 200)
        return response.json

    def pair(self, payload):
        self.attempt += 1
        return self.client.post('/api/mobile/pair', json={
            'qr_payload':payload, 'device_name':'Disposable QR phone', 'platform':'android'},
            environ_overrides={'REMOTE_ADDR':f'192.168.1.{self.attempt+30}'})

    def test_generated_payload_is_same_temporary_code_not_permanent_credential(self):
        data=self.generate(); fields=parse_invitation(data['qr_payload'])
        self.assertEqual(fields['code'],data['pairing_code'])
        self.assertEqual(fields['address'],self.base)
        self.assertEqual(fields['system'],data['system']['system_id'])
        self.assertEqual(data['expires_in'],300)
        self.assertEqual(set(fields), {'v','scheme','host','port','code','system','address'})
        self.assertNotIn('credential',data['qr_payload'])

    def test_svg_generated_locally_with_white_background(self):
        image=self.generate()['qr_image']
        self.assertTrue(image.startswith('data:image/svg+xml;base64,'))
        svg=b64decode(image.split(',')[1])
        self.assertIn(b'<svg',svg);self.assertIn(b'white',svg)
        self.assertNotIn(b'<script',svg)

    def test_qr_pair_and_replay_use_existing_exchange(self):
        data=self.generate(); response=self.pair(data['qr_payload'])
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.store.authenticate(response.json['device_credential'])['system'],data['system'])
        replay=self.pair(data['qr_payload'])
        self.assertEqual((replay.status_code,replay.json['code']),(409,'used_code'))
        with self.store.connection() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM paired_devices').fetchone()[0],1)

    def test_expired_qr_cannot_pair(self):
        with patch('mobile_pairing.time',return_value=1000):data=self.generate()
        with patch('mobile_pairing.time',return_value=1301):response=self.pair(data['qr_payload'])
        self.assertEqual((response.status_code,response.json['code']),(410,'expired_code'))

    def test_wrong_system_rejected_without_consuming_code(self):
        data=self.generate()
        bad=data['qr_payload'].replace(data['system']['system_id'],str(uuid4()))
        response=self.pair(bad)
        self.assertEqual(response.json['code'],'wrong_system')
        self.assertEqual(self.pair(data['qr_payload']).status_code,200)

    def test_new_invitation_replaces_old_qr_and_manual_code(self):
        old=self.generate(); new=self.generate()
        self.assertEqual(self.pair(old['qr_payload']).json['code'],'invalidated_code')
        response=self.client.post('/api/mobile/pair',json={'pairing_code':new['pairing_code'],
            'device_name':'Manual fallback','platform':'ios'})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.pair(new['qr_payload']).json['code'],'used_code')

    def test_manual_pairing_without_qr_dependency(self):
        data=self.client.post('/api/mobile/pairing/generate',json={}).json
        self.assertNotIn('qr_payload',data)
        self.assertEqual(self.client.post('/api/mobile/pair',json={'pairing_code':data['pairing_code'],
            'device_name':'Manual','platform':'android'}).status_code,200)

    def test_malformed_and_unknown_fields_versions_rejected(self):
        payload=self.generate()['qr_payload']
        for bad in ('https://example.com', '', None, 'x'*1025, payload+'&v=1',
                    payload+'&secret=bad',payload.replace('v=1','v=2'),payload+'#fragment',
                    payload.replace('VG-','XX-'),payload.replace('&code=','&missing='),payload+'\n'):
            with self.subTest(payload_type=type(bad).__name__):
                self.assertEqual(self.pair(bad).status_code,400)

    def test_private_address_and_port_validation(self):
        for bad in ('http://127.0.0.1:5050','http://localhost:5050','http://8.8.8.8:5050',
                    'http://192.168.1.20','http://192.168.1.20:0','http://192.168.1.20:65536',
                    self.base+'/api',self.base+'?x=y','http://user@192.168.1.20:5050',
                    'file://192.168.1.20:5050','http://[::1]:5050',self.base+'\n'):
            with self.subTest(address=bad):
                self.assertEqual(self.client.post('/api/mobile/pairing/generate',json={'address':bad}).status_code,400)
        self.assertEqual(address('https://[fd00::1]:5050')['scheme'],'https')

    def test_invalid_address_does_not_replace_active_invitation(self):
        data=self.generate()
        self.client.post('/api/mobile/pairing/generate',json={'address':'https://example.com'})
        self.assertEqual(self.pair(data['qr_payload']).status_code,200)

    def test_qr_generation_failure_preserves_manual_invitation(self):
        with patch('mobile_api.qr_image',side_effect=PairingError('qr_unavailable','Manual pairing available.',503)):
            data=self.generate()
        self.assertIn('qr_warning',data)
        self.assertEqual(self.pair(data['qr_payload']).status_code,200)

    def test_qr_pairing_revocation_unchanged(self):
        response=self.pair(self.generate()['qr_payload'])
        self.store.revoke(response.json['device']['device_id'])
        with self.assertRaises(PairingError) as caught:self.store.authenticate(response.json['device_credential'])
        self.assertEqual(caught.exception.status,401)

    def test_generation_and_web_endpoints_remain_local_only(self):
        for path in ('/api/mobile/pairing/generate','/api/mobile/devices','/','/settings','/api/settings','/api/video/start'):
            response=self.client.post(path,json={},environ_overrides={'REMOTE_ADDR':'192.168.1.30'})
            self.assertEqual(response.status_code,403)

    def test_simultaneous_redeem_allows_one_device(self):
        data=self.generate()
        def redeem(_):
            try:
                self.store.pair(dict(qr_payload=data['qr_payload'],device_name='Race',platform='android'))
                return 'paired'
            except PairingError as error:return error.code
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(redeem,range(2)))
        self.assertCountEqual(results,['paired','used_code'])


if __name__=='__main__':unittest.main()
