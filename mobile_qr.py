"""Version 1, LAN-only temporary pairing invitations; never permanent credentials."""
from base64 import b64encode
from ipaddress import ip_address, ip_network
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID
import re

from mobile_pairing import CODE, PairingError

NETWORKS = tuple(map(ip_network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', 'fc00::/7')))
FIELDS = {'v', 'scheme', 'host', 'port', 'code', 'system'}


def invalid(message='Invalid VisionGuard QR invitation. Generate a new QR on the laptop.'):
    return PairingError('invalid_qr', message)


def address(value):
    """Only explicit private LAN IPs; no DNS, paths, userinfo or redirects."""
    if not isinstance(value, str) or len(value) > 512 or re.search(r'\s', value):
        raise invalid('Enter the laptop private LAN IP address and port for QR pairing.')
    try:
        uri = urlsplit(value)
        host = ip_address(uri.hostname or '')
        port = uri.port
        if (uri.scheme not in ('http', 'https') or not any(host in network for network in NETWORKS)
                or '%' in str(host) or uri.username is not None or uri.password is not None
                or uri.path not in ('', '/') or uri.query or uri.fragment
                or port is None or not 1 <= port <= 65535):
            raise ValueError()
    except ValueError:
        raise invalid('Use a private LAN IP and explicit port, for example http://192.168.1.20:5050.') from None
    return dict(scheme=uri.scheme, host=str(host), port=str(port))


def parse_invitation(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 1024 or re.search(r'\s', value):
        raise invalid()
    try:
        uri = urlsplit(value)
        if uri.scheme != 'visionguard' or uri.netloc != 'pair' or uri.path or uri.fragment:
            raise ValueError()
        query = parse_qs(uri.query, keep_blank_values=True, strict_parsing=True, max_num_fields=6)
        if set(query) != FIELDS or any(len(v) != 1 or not v[0] for v in query.values()):
            raise ValueError()
        fields = {k: v[0] for k, v in query.items()}
        if fields['v'] != '1':
            raise invalid('This QR version is not supported. Generate a current VisionGuard QR.')
        if not CODE.fullmatch(fields['code']) or str(UUID(fields['system'])) != fields['system']:
            raise ValueError()
        host = fields['host']
        base = f"{fields['scheme']}://{'['+host+']' if ':' in host else host}:{fields['port']}"
        checked = address(base)
        if any(fields[k] != checked[k] for k in checked):
            raise ValueError()
        return dict(fields, address=base)
    except (ValueError, TypeError):
        raise invalid() from None


def invitation(code, system_id, base):
    fields = address(base)
    value = 'visionguard://pair?' + urlencode(dict(v='1', **fields, code=code, system=system_id))
    parse_invitation(value)
    return value


def qr_image(value):
    # Lazy local dependency: failure does not stop Flask/manual pairing.
    try:
        import qrcode
        from qrcode.image.svg import SvgPathFillImage
        image = qrcode.make(value, image_factory=SvgPathFillImage, border=4)
        return 'data:image/svg+xml;base64,' + b64encode(image.to_string()).decode('ascii')
    except Exception:
        raise PairingError('qr_unavailable', 'Local QR generation is unavailable. Manual pairing still works.', 503) from None
