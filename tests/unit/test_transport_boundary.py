import asyncio
import os
import socket
import unittest
from unittest.mock import AsyncMock, Mock, patch

from secure_obs_mcp.obs_client import CONTROL_LIMIT, ENDPOINT, NoRedirectConnect, PNG_LIMIT, open_loopback


class TransportBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_numeric_loopback_proxy_compression_and_limits_T03_T17(self):
        loop = asyncio.get_running_loop()
        for png, limit in ((False, CONTROL_LIMIT), (True, PNG_LIMIT)):
            sock = Mock()
            dial = AsyncMock(return_value="synthetic-socket")
            with patch.dict(os.environ, {"HTTP_PROXY": "http://untrusted.invalid:1",
                                         "ALL_PROXY": "socks5://untrusted.invalid:1"}), patch(
                    "secure_obs_mcp.obs_client.socket.socket", return_value=sock) as factory, patch.object(
                    loop, "sock_connect", new=AsyncMock()) as connect_socket, patch(
                    "secure_obs_mcp.obs_client.NoRedirectConnect", new=dial):
                self.assertEqual(await open_loopback(png=png), "synthetic-socket")
                factory.assert_called_once_with(socket.AF_INET, socket.SOCK_STREAM)
                connect_socket.assert_awaited_once_with(sock, ("127.0.0.1", 4455))
                self.assertEqual(dial.call_args.args, (ENDPOINT,))
                self.assertIsNone(dial.call_args.kwargs["proxy"])
                self.assertIsNone(dial.call_args.kwargs["compression"])
                self.assertEqual(dial.call_args.kwargs["max_size"], limit)

    async def test_redirect_is_never_followed_T03(self):
        client = NoRedirectConnect("ws://127.0.0.1:4455", proxy=None)
        error = RuntimeError("synthetic redirect")
        self.assertIs(client.process_redirect(error), error)
