"""Startup checks with mocked sockets; no server, camera, AI or database."""
from unittest import TestCase
from unittest.mock import Mock, call, patch

from server_startup import ensure_server_not_running


class SingleServerTests(TestCase):
    @patch('server_startup.socket.create_connection')
    def test_existing_localhost_listener_blocks_wildcard_start(self, connect):
        connection = Mock()
        connect.return_value = connection
        with self.assertRaisesRegex(SystemExit, 'already has a running server'):
            ensure_server_not_running(5050, '0.0.0.0')
        connection.close.assert_called_once()

    @patch('server_startup.socket.create_connection', side_effect=ConnectionRefusedError)
    def test_unused_port_can_start(self, connect):
        ensure_server_not_running(5050, '0.0.0.0')
        self.assertEqual(connect.call_args_list,
                         [call(('127.0.0.1', 5050), timeout=0.3), call(('::1', 5050), timeout=0.3)])

    @patch('server_startup.socket.create_connection')
    def test_ipv6_listener_also_blocks_second_server(self, connect):
        connection = Mock()
        connect.side_effect = [ConnectionRefusedError(), connection]
        with self.assertRaises(SystemExit):
            ensure_server_not_running(5050)
        connection.close.assert_called_once()
