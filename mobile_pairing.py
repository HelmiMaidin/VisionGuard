"""Pairing-only SQLite storage. Never imports the app, camera, AI or event modules.

Schema creation is explicit: the user runs tools/initialize_mobile_pairing.py.
Constructing this store does not open or change the database.
"""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from hmac import compare_digest
import logging
from pathlib import Path
import re
import secrets
import sqlite3
from time import time
from uuid import UUID, uuid4

from mobile_config import PAIRING_LIFETIME_SECONDS

LOGGER = logging.getLogger(__name__)
ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
CODE = re.compile(r'VG-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}\Z')
CREDENTIAL = re.compile(r'[A-Za-z0-9_-]{43}\Z')


class PairingError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code, self.status = code, status


def stamp(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat(timespec='seconds') if value is not None else None


def digest(value):
    return sha256(value.encode('utf-8')).hexdigest()


def public_device(row):
    return dict(device_id=row['device_id'], device_name=row['device_name'],
                platform=row['platform'], paired_at=stamp(row['paired_at']),
                last_seen=stamp(row['last_seen']), active=bool(row['active']))


class PairingStore:
    def __init__(self, path, system_name='VisionGuard Laptop'):
        self.path = Path(path)
        self.system_name = system_name[:80] or 'VisionGuard Laptop'

    @contextmanager
    def connection(self):
        if not self.path.is_file():
            raise PairingError('storage_unavailable',
                               'Pairing storage is not ready. Initialize it manually on the laptop.', 503)
        try:
            with closing(sqlite3.connect(self.path, timeout=1)) as connection:
                connection.row_factory = sqlite3.Row
                with connection:
                    yield connection
        except sqlite3.Error:
            LOGGER.exception('Mobile pairing storage operation failed')
            raise PairingError('storage_unavailable',
                               'Pairing storage is unavailable. Check the laptop setup and try again.', 503) from None

    def initialize(self):
        """Manual setup only; adds tables, never rewrites surveillance records."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            # Execute individually so all schema and identity changes share one transaction.
            connection.execute('BEGIN IMMEDIATE')
            connection.execute('''CREATE TABLE IF NOT EXISTS mobile_system (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                system_id TEXT NOT NULL UNIQUE, created_at REAL NOT NULL)''')
            connection.execute('''CREATE TABLE IF NOT EXISTS pairing_tokens (
                id INTEGER PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE,
                created_at REAL NOT NULL, expires_at REAL NOT NULL, used_at REAL,
                status TEXT NOT NULL CHECK(status IN ('active','used','expired','invalidated')))''')
            connection.execute('''CREATE TABLE IF NOT EXISTS paired_devices (
                id INTEGER PRIMARY KEY, device_id TEXT NOT NULL UNIQUE,
                device_name TEXT NOT NULL, platform TEXT NOT NULL CHECK(platform IN ('android','ios')),
                credential_hash TEXT NOT NULL UNIQUE, paired_at REAL NOT NULL,
                last_seen REAL, active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)))''')
            connection.execute('CREATE INDEX IF NOT EXISTS idx_pairing_token_status ON pairing_tokens(status,expires_at)')
            connection.execute('INSERT OR IGNORE INTO mobile_system(singleton,system_id,created_at) VALUES(1,?,?)',
                               (str(uuid4()), time()))

    def identity(self, connection):
        row = connection.execute('SELECT system_id FROM mobile_system WHERE singleton=1').fetchone()
        if row is None:
            raise PairingError('storage_unavailable', 'Initialize pairing storage on the laptop first.', 503)
        return dict(system_id=row['system_id'], system_name=self.system_name)

    def overview(self):
        with self.connection() as connection:
            system = self.identity(connection)
            devices = [public_device(row) for row in connection.execute(
                'SELECT * FROM paired_devices ORDER BY paired_at DESC, id DESC')]
            active_code = connection.execute("SELECT 1 FROM pairing_tokens WHERE status='active' AND expires_at>? LIMIT 1", (time(),)).fetchone() is not None
        return dict(system=system, devices=devices, pairing_code_available=active_code,
                    connected_devices=sum(device['active'] for device in devices))

    def generate(self):
        now = time()
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            system = self.identity(connection)
            connection.execute("UPDATE pairing_tokens SET status='expired' WHERE status='active' AND expires_at<=?", (now,))
            connection.execute("UPDATE pairing_tokens SET status='invalidated' WHERE status='active'")
            # Keep a bounded short history for useful expired/used-code errors.
            connection.execute('DELETE FROM pairing_tokens WHERE created_at<?', (now - 86400,))
            connection.execute('''DELETE FROM pairing_tokens WHERE id NOT IN
                                  (SELECT id FROM pairing_tokens ORDER BY id DESC LIMIT 99)''')
            for _ in range(5):
                letters = ''.join(secrets.choice(ALPHABET) for _ in range(8))
                code = 'VG-' + letters[:4] + '-' + letters[4:]
                try:
                    connection.execute('''INSERT INTO pairing_tokens(token_hash,created_at,expires_at,status)
                                          VALUES(?,?,?,'active')''',
                                       (digest(code), now, now + PAIRING_LIFETIME_SECONDS))
                    break
                except sqlite3.IntegrityError:
                    continue
            else:
                raise PairingError('generation_failed', 'Could not generate a pairing code. Try again.', 503)
        return dict(pairing_code=code, expires_at=stamp(now + PAIRING_LIFETIME_SECONDS),
                    expires_in=PAIRING_LIFETIME_SECONDS, server_time=stamp(now), system=system)

    def pair(self, data):
        expected_system = None
        if isinstance(data, dict) and set(data) == {'qr_payload', 'device_name', 'platform'}:
            from mobile_qr import parse_invitation
            fields = parse_invitation(data['qr_payload'])
            expected_system = fields['system']
            data = dict(pairing_code=fields['code'], device_name=data['device_name'], platform=data['platform'])
        if not isinstance(data, dict) or set(data) != {'pairing_code', 'device_name', 'platform'}:
            raise PairingError('invalid_request', 'Enter a pairing code, device name and supported phone platform.')
        code, name, platform = data['pairing_code'], data['device_name'], data['platform']
        if not isinstance(code, str) or len(code) > 32:
            raise PairingError('invalid_code', 'That pairing code is invalid. Check the code shown on your laptop.')
        code = code.strip().upper()
        if not CODE.fullmatch(code):
            raise PairingError('invalid_code', 'That pairing code is invalid. Check the code shown on your laptop.')
        if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 80
                or any(ord(char) < 32 or ord(char) == 127 for char in name)):
            raise PairingError('invalid_device', 'Use a device name of 1–80 characters without control characters.')
        if platform not in ('android', 'ios'):
            raise PairingError('invalid_platform', 'This step supports the Android and iOS apps only.')
        now = time()
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            system = self.identity(connection)
            if expected_system is not None and expected_system != system['system_id']:
                raise PairingError('wrong_system', 'This invitation belongs to a different VisionGuard system.')
            token = connection.execute('SELECT * FROM pairing_tokens WHERE token_hash=?', (digest(code),)).fetchone()
            if token is None:
                raise PairingError('invalid_code', 'That pairing code is invalid. Generate a new code on your laptop.')
            if token['status'] == 'used':
                raise PairingError('used_code', 'That code has already been used. Generate another code for this phone.', 409)
            if token['expires_at'] <= now or token['status'] == 'expired':
                raise PairingError('expired_code', 'That code has expired. Generate a new code on your laptop.', 410)
            if token['status'] != 'active':
                raise PairingError('invalidated_code', 'A newer pairing code replaced this one. Use the latest code.', 409)
            device_id = str(uuid4())
            credential = secrets.token_urlsafe(32)  # 256 random bits, separate from the temporary code.
            connection.execute('''INSERT INTO paired_devices
                (device_id,device_name,platform,credential_hash,paired_at,last_seen,active)
                VALUES(?,?,?,?,?,?,1)''', (device_id, name.strip(), platform, digest(credential), now, now))
            connection.execute("UPDATE pairing_tokens SET status='used',used_at=? WHERE id=? AND status='active'",
                               (now, token['id']))
            row = connection.execute('SELECT * FROM paired_devices WHERE device_id=?', (device_id,)).fetchone()
            device = public_device(row)
        # This is the only response that returns the raw credential. Never log it.
        return dict(system=system, device=device, device_credential=credential)

    def authenticate(self, credential):
        if not isinstance(credential, str) or not CREDENTIAL.fullmatch(credential):
            raise PairingError('unauthorized', 'This device is not connected. Pair it with VisionGuard again.', 401)
        hashed = digest(credential)
        now = time()
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT * FROM paired_devices WHERE credential_hash=?', (hashed,)).fetchone()
            if row is None or not compare_digest(row['credential_hash'], hashed) or not row['active']:
                raise PairingError('unauthorized', 'This device connection is invalid or revoked. Pair again.', 401)
            if row['last_seen'] is None or now - row['last_seen'] >= 60:
                connection.execute('UPDATE paired_devices SET last_seen=? WHERE id=? AND active=1', (now, row['id']))
                row = connection.execute('SELECT * FROM paired_devices WHERE id=?', (row['id'],)).fetchone()
            system, device = self.identity(connection), public_device(row)
        return dict(system=system, device=device)

    def revoke(self, device_id):
        try:
            normalized = str(UUID(device_id))
        except (ValueError, TypeError, AttributeError):
            raise PairingError('invalid_device', 'Choose a valid paired device.') from None
        with self.connection() as connection:
            changed = connection.execute('UPDATE paired_devices SET active=0 WHERE device_id=?', (normalized,)).rowcount
            if not changed:
                raise PairingError('device_not_found', 'That paired device was not found.', 404)
        return dict(device_id=normalized, active=False)
