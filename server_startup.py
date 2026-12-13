"""Reject an already-running local server before loading AI or touching storage."""
import socket


def ensure_server_not_running(port, host='127.0.0.1'):
    # A wildcard listener and a loopback-only listener can coexist on macOS.
    # Check both loopbacks even when this launch would listen on all interfaces.
    addresses = ['127.0.0.1', '::1']
    if host not in ('0.0.0.0', '::', 'localhost', *addresses):
        addresses.append(host)
    for address in addresses:
        try:
            connection = socket.create_connection((address, port), timeout=0.3)
        except OSError:
            continue
        connection.close()
        raise SystemExit(
            f'VisionGuard startup stopped: port {port} already has a running server. '
            f'Open http://127.0.0.1:{port}/settings or stop the existing server '
            'before starting another one. No additional server was launched.'
        )
