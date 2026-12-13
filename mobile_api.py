"""Small pairing API and local-admin boundary; no surveillance imports."""
from collections import OrderedDict, deque
from functools import wraps
from ipaddress import ip_address
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from flask import Blueprint, g, jsonify, request
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge

from mobile_config import (PAIRING_ATTEMPTS_PER_MINUTE, PAIRING_GLOBAL_ATTEMPTS,
                           PAIRING_GLOBAL_WINDOW_SECONDS, PAIRING_REQUEST_BYTES)
from mobile_pairing import PairingError
from mobile_incidents import register_incident_routes
from settings_store import SETTING_RANGES
from mobile_qr import address as qr_address, invitation, qr_image

# Endpoint names, not a permissive /api/mobile/* prefix. Management stays local.
PHONE_ENDPOINTS = frozenset('mobile_pairing.' + name for name in (
    'pair', 'connection', 'disconnect', 'status', 'incidents', 'incident', 'evidence', 'review', 'push_token', 'runtime_settings'))


def loopback_peer():
    try:
        address = ip_address(request.remote_addr or '')
        return address.is_loopback or bool(getattr(address, 'ipv4_mapped', None)
                                           and address.ipv4_mapped.is_loopback)
    except ValueError:
        return False


def local_admin():
    # Remote address is the real socket peer: never trust X-Forwarded-For here.
    # Checking Host also prevents a loopback DNS-rebinding origin from acting as admin.
    host = urlsplit(request.host_url).hostname
    if not loopback_peer() or host not in ('localhost', '127.0.0.1', '::1'):
        raise PairingError('local_admin_required', 'Manage paired devices from localhost on the VisionGuard laptop.', 403)
    origin = request.headers.get('Origin')
    if origin is not None and origin != request.host_url.rstrip('/'):
        raise PairingError('invalid_origin', 'Open Settings directly on the VisionGuard laptop.', 403)
    if request.headers.get('Sec-Fetch-Site') not in (None, 'none', 'same-origin'):
        raise PairingError('invalid_origin', 'Open Settings directly on the VisionGuard laptop.', 403)


class AttemptLimiter:
    """Bounded single-process safeguard; reset on restart, not a deployment limiter."""
    def __init__(self):
        self.lock = Lock()
        self.addresses = OrderedDict()
        self.all_attempts = deque()

    def check(self, address):
        now = monotonic()
        with self.lock:
            while self.all_attempts and now - self.all_attempts[0] >= PAIRING_GLOBAL_WINDOW_SECONDS:
                self.all_attempts.popleft()
            recent = self.addresses.pop(address, deque())
            while recent and now - recent[0] >= 60:
                recent.popleft()
            self.addresses[address] = recent
            while len(self.addresses) > 256:
                self.addresses.popitem(last=False)
            wait = 0
            if len(recent) >= PAIRING_ATTEMPTS_PER_MINUTE:
                wait = max(wait, 60 - (now - recent[0]))
            if len(self.all_attempts) >= PAIRING_GLOBAL_ATTEMPTS:
                wait = max(wait, PAIRING_GLOBAL_WINDOW_SECONDS - (now - self.all_attempts[0]))
            if wait:
                error = PairingError('rate_limited', f'Too many pairing attempts. Try again in {int(wait) + 1} seconds.', 429)
                error.retry_after = int(wait) + 1
                raise error
            recent.append(now)
            self.all_attempts.append(now)


def register_mobile_api(app, store, incidents=None, push=None, settings=None):
    blueprint = Blueprint('mobile_pairing', __name__, url_prefix='/api/mobile')
    limiter = AttemptLimiter()

    def failure(error):
        response = jsonify(success=False, code=error.code, message=str(error))
        response.status_code = error.status
        if error.status == 429:
            response.headers['Retry-After'] = str(getattr(error, 'retry_after', 60))
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @app.before_request
    def keep_surveillance_local():
        # Binding to the LAN must NOT expose existing unauthenticated web controls,
        # stored evidence, settings or deletion endpoints. No proxy support is enabled.
        if not loopback_peer() and request.endpoint not in PHONE_ENDPOINTS:
            return failure(PairingError('local_only', 'The VisionGuard web dashboard is available on the laptop only.', 403))
        if request.endpoint not in PHONE_ENDPOINTS:
            # Apply the same Host/Origin checks to every laptop route. A remote
            # website can otherwise submit a simple POST to a loopback control.
            try:
                local_admin()
            except PairingError as error:
                return failure(error)
        return None

    @blueprint.before_request
    def bounded_body():
        request.max_content_length = PAIRING_REQUEST_BYTES

    @blueprint.after_request
    def private_response(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Pragma'] = 'no-cache'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @blueprint.errorhandler(PairingError)
    def pairing_failure(error):
        return failure(error)

    @blueprint.errorhandler(RequestEntityTooLarge)
    def too_large(error):
        return failure(PairingError('invalid_request', 'Pairing request is too large.', 413))

    @blueprint.errorhandler(BadRequest)
    def malformed(error):
        return failure(PairingError('invalid_request', 'Send a valid JSON pairing request.'))

    @blueprint.errorhandler(500)
    def server_error(error):
        return failure(PairingError('unavailable', 'VisionGuard could not complete this request. Please retry.', 503))

    def body():
        if not request.is_json:
            raise PairingError('invalid_request', 'Send a JSON request.')
        value = request.get_json(silent=True)
        if not isinstance(value, dict):
            raise PairingError('invalid_request', 'Send a valid JSON object.')
        return value

    def authenticated(handler):
        @wraps(handler)
        def guarded(*args, **kwargs):
            try:
                authorization = request.headers.get('Authorization', '')
                scheme, separator, credential = authorization.partition(' ')
                if scheme.lower() != 'bearer' or not separator:
                    raise PairingError('unauthorized', 'Pair this phone with VisionGuard first.', 401)
                g.mobile_registration = store.authenticate(credential)
            except PairingError as error:
                return failure(error)
            return handler(*args, **kwargs)
        return guarded

    # Shared authentication for every dedicated post-pairing mobile endpoint.
    app.extensions['visionguard_mobile_auth'] = authenticated
    app.extensions['visionguard_pairing_store'] = store

    @blueprint.get('/devices')
    def devices():
        local_admin()
        return jsonify(success=True, **store.overview())

    @blueprint.post('/pairing/generate')
    def generate():
        local_admin()
        data = body()
        if set(data) - {'address'}:
            raise PairingError('invalid_request', 'Send only an optional laptop LAN address.')
        if data:
            qr_address(data['address'])  # Validate before invalidating an existing invitation.
        result = store.generate()
        if data:
            payload = invitation(result['pairing_code'], result['system']['system_id'], data['address'])
            result['qr_payload'] = payload
            try:
                result['qr_image'] = qr_image(payload)
            except PairingError as error:
                result['qr_warning'] = str(error)  # The same manual code remains usable.
        return jsonify(success=True, **result)

    @blueprint.post('/devices/<device_id>/revoke')
    def revoke(device_id):
        local_admin()
        if body():
            raise PairingError('invalid_request', 'Send an empty JSON object to revoke a device.')
        return jsonify(success=True, device=store.revoke(device_id))

    @blueprint.post('/pair')
    def pair():
        limiter.check(request.remote_addr or 'unknown')
        return jsonify(success=True, **store.pair(body()))

    @blueprint.get('/connection')
    @authenticated
    def connection():
        return jsonify(success=True, **g.mobile_registration)

    @blueprint.post('/disconnect')
    @authenticated
    def disconnect():
        if body():
            raise PairingError('invalid_request', 'Send an empty JSON object to disconnect.')
        store.revoke(g.mobile_registration['device']['device_id'])
        return jsonify(success=True, message='Device disconnected.')

    @blueprint.post('/push-token')
    @authenticated
    def push_token():
        if push is None:
            raise PairingError('unavailable','Notifications are not configured on this laptop.',503)
        return jsonify(success=True, preferences=push.update(g.mobile_registration['device'],body()))

    @blueprint.route('/settings', methods=['GET', 'PATCH'])
    @authenticated
    def runtime_settings():
        if settings is None:
            raise PairingError('storage_unavailable', 'Runtime settings are unavailable.', 503)
        try:
            if request.method == 'PATCH':
                values = settings.update(body())
            else:
                if not settings.reload():
                    raise OSError('Settings storage is unavailable. Retry when the laptop recovers.')
                values = settings.snapshot()
            return jsonify(success=True, settings=values,
                           ranges={key: dict(min=limits[0], max=limits[1])
                                   for key, limits in SETTING_RANGES.items()},
                           low_light_modes=['auto', 'on', 'off'], warning=settings.error)
        except ValueError as error:
            raise PairingError('invalid_settings', str(error)) from None
        except OSError:
            raise PairingError('storage_unavailable', 'Settings could not be read or saved. Retry without disconnecting.', 503) from None

    register_incident_routes(blueprint, authenticated, body, incidents)
    app.register_blueprint(blueprint)
