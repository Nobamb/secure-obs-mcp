"""Authenticated OBS v5 transport; bounded, fixed endpoint, no mutation retry."""

import asyncio
import base64
from collections.abc import Callable
from contextlib import suppress
import hashlib
import json
import socket
from uuid import uuid4

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from secure_obs_mcp.errors import ObsError
from secure_obs_mcp.policy import MUTATIONS, PROFILE_KEYS, RpcPolicy

ENDPOINT = "ws://127.0.0.1:4455"
CONTROL_LIMIT = 1024**2
PNG_LIMIT = 44 * 1024**2
RPC_TIMEOUT = 5.0


class NoRedirectConnect(connect):
    def process_redirect(self, exc: Exception) -> Exception:
        return exc


async def open_loopback(*, png: bool):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setblocking(False)
    try:
        await asyncio.wait_for(asyncio.get_running_loop().sock_connect(sock, ("127.0.0.1", 4455)), 3)
        return await NoRedirectConnect(
            ENDPOINT, sock=sock, proxy=None, compression=None,
            subprotocols=["obswebsocket.json"], max_size=PNG_LIMIT if png else CONTROL_LIMIT,
            max_queue=4, open_timeout=3, close_timeout=1, ping_interval=10, ping_timeout=5,
            user_agent_header=None,
        )
    except BaseException:
        sock.close()
        raise


def auth_response(password: str, salt: str, challenge: str) -> str:
    secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest())
    return base64.b64encode(hashlib.sha256(secret + challenge.encode()).digest()).decode()


def decode_message(raw: str) -> tuple[int, dict]:
    try:
        if not isinstance(raw, str):
            raise ValueError
        message = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if (type(message) is not dict or type(message.get("op")) is not int
                or type(message.get("d")) is not dict):
            raise ValueError
        return message["op"], message["d"]
    except (ValueError, TypeError):
        raise ObsError("OBS_UNAVAILABLE") from None


class ObsClient:
    def __init__(self, policy: RpcPolicy, password: Callable[[], str], *, png: bool = False):
        self.policy = policy
        self.password = password
        self.png = png
        self.png_sent = False
        self.socket = None
        self.reader: asyncio.Task | None = None
        self.pending: dict[str, tuple[str, asyncio.Future]] = {}
        self.retired_stops: dict[str, Callable[[dict], None]] = {}
        self.send_lock = asyncio.Lock()
        self.connect_lock = asyncio.Lock()
        self.generation = 0
        self.version: dict = {}
        self.requests: frozenset[str] = frozenset()
        self.on_event: Callable[[dict], None] = lambda event: None
        self.on_disconnect: Callable[[], None] = lambda: None

    @property
    def connected(self) -> bool:
        return self.socket is not None and self.reader is not None and not self.reader.done()

    async def _decode(self, raw: str) -> tuple[int, dict]:
        if self.png:
            return await asyncio.to_thread(decode_message, raw)
        return decode_message(raw)

    async def connect(self) -> None:
        # At most one attempt per explicit operation. Authentication is never retried.
        async with self.connect_lock:
            if self.connected:
                return
            await self.close()
            try:
                self.socket = await open_loopback(png=self.png)
                op, hello = await self._decode(await asyncio.wait_for(self.socket.recv(), 3))
                if op != 0 or type(hello.get("rpcVersion")) is not int or hello["rpcVersion"] < 1:
                    raise ObsError("UNSUPPORTED_RPC")
                authentication = hello.get("authentication")
                if not isinstance(authentication, dict):
                    raise ObsError("AUTH_REQUIRED")
                if any(not isinstance(authentication.get(k), str) or not 1 <= len(authentication[k]) <= 256
                       for k in ("salt", "challenge")):
                    raise ObsError("AUTH_FAILED")
                password = self.password()
                if not password:
                    raise ObsError("AUTH_REQUIRED")
                response = auth_response(password, authentication["salt"], authentication["challenge"])
                del password
                await self.socket.send(json.dumps({"op": 1, "d": {
                    "rpcVersion": 1, "authentication": response,
                    "eventSubscriptions": 0 if self.png else 64}}))
                op, identified = await self._decode(await asyncio.wait_for(self.socket.recv(), 3))
                if (op != 2 or type(identified.get("negotiatedRpcVersion")) is not int
                        or identified["negotiatedRpcVersion"] != 1):
                    raise ObsError("AUTH_FAILED")
                self.generation += 1
                self.reader = asyncio.create_task(self._read())
                # PNG connections are restricted to a single screenshot request.
                if not self.png:
                    version = await self.request("GetVersion")
                    if (type(version.get("availableRequests")) is not list
                            or any(type(x) is not str for x in version["availableRequests"])
                            or type(version.get("rpcVersion")) is not int
                            or version["rpcVersion"] != 1
                            or any(not isinstance(version.get(k), str) for k in
                                   ("obsVersion", "obsWebSocketVersion"))):
                        raise ObsError("UNSUPPORTED_RPC")
                    self.version = version
                    self.requests = frozenset(version["availableRequests"])
                    if not {"GetRecordStatus", "GetStreamStatus", "GetVirtualCamStatus"} <= self.requests:
                        raise ObsError("UNSUPPORTED_RPC")
            except BaseException as error:
                await self.close()
                if isinstance(error, (ObsError, asyncio.CancelledError)):
                    raise
                code = "AUTH_FAILED" if isinstance(error, ConnectionClosed) and error.rcvd and error.rcvd.code == 4009 else "OBS_UNAVAILABLE"
                raise ObsError(code) from None

    async def _read(self) -> None:
        try:
            async for raw in self.socket:
                op, data = await self._decode(raw)
                if op == 5 and not self.png:
                    if data.get("eventType") == "RecordStateChanged":
                        if data.get("eventIntent") != 64 or not isinstance(data.get("eventData"), dict):
                            raise ObsError("STATE_UNKNOWN")
                        self.on_event(data)
                elif op == 7:
                    request_id = data.get("requestId")
                    if request_id in self.retired_stops:
                        status = data.get("requestStatus", {})
                        response = data.get("responseData", {})
                        if (data.get("requestType") != "StopRecord" or status.get("result") is not True
                                or type(status.get("code")) is not int or status["code"] != 100
                                or not isinstance(response, dict)):
                            raise ObsError("STATE_UNKNOWN")
                        self.retired_stops.pop(request_id)(response)
                        continue
                    if request_id not in self.pending:
                        raise ObsError("STATE_UNKNOWN")
                    request, future = self.pending[request_id]
                    status = data.get("requestStatus")
                    if (data.get("requestType") != request or not isinstance(status, dict)
                            or type(status.get("result")) is not bool
                            or type(status.get("code")) is not int):
                        raise ObsError("STATE_UNKNOWN")
                    if not future.done():
                        if status["result"] and status["code"] == 100:
                            result = data.get("responseData", {})
                            if not isinstance(result, dict):
                                raise ObsError("STATE_UNKNOWN")
                            future.set_result(result)
                        else:
                            future.set_exception(ObsError("UNSUPPORTED_RPC"))
                else:
                    raise ObsError("STATE_UNKNOWN")
        except (Exception, asyncio.CancelledError):
            pass
        finally:
            self.on_disconnect()
            for _, future in self.pending.values():
                if not future.done():
                    future.set_exception(ObsError("STATE_UNKNOWN"))
            if self.socket:
                await self.socket.close()

    async def request(self, request: str, data: dict | None = None, *, guard=None,
                      on_sent: Callable[[], None] | None = None,
                      terminal_event: asyncio.Event | None = None, late_stop=None) -> dict:
        if not self.connected:
            raise ObsError("OBS_UNAVAILABLE")
        if self.requests and request not in self.requests:
            raise ObsError("UNSUPPORTED_RPC")
        if request == "GetProfileParameter" and self.version.get("obsVersion") not in PROFILE_KEYS:
            raise ObsError("UNSUPPORTED_RPC")
        request_data = {} if data is None else dict(data)
        future = asyncio.get_running_loop().create_future()
        request_id = uuid4().hex
        try:
            async with self.send_lock:
                if len(self.pending) >= 8:
                    raise ObsError("BUSY")
                if self.png and self.png_sent:
                    raise ObsError("BUSY")
                self.policy.validate(request, request_data, png=self.png, guard=guard)
                if self.png:
                    self.png_sent = True
                self.pending[request_id] = (request, future)
                if on_sent:
                    on_sent()
                await self.socket.send(json.dumps({"op": 6, "d": {
                    "requestType": request, "requestId": request_id, "requestData": request_data}},
                    allow_nan=False))
            return await asyncio.wait_for(asyncio.shield(future), RPC_TIMEOUT)
        except TimeoutError:
            # An uninterrupted, observed stop event may replace only the stop response.
            # Late responses keep their correlation and can invalidate a conflicting path.
            if (request == "StopRecord" and terminal_event and terminal_event.is_set()
                    and self.connected and late_stop is not None):
                self.retired_stops[request_id] = late_stop
                while len(self.retired_stops) > 100:
                    self.retired_stops.pop(next(iter(self.retired_stops)))
                return {}
            await self.close()
            raise ObsError("STATE_UNKNOWN" if request in MUTATIONS else "OBS_UNAVAILABLE") from None
        except asyncio.CancelledError:
            # A lost response may hide a successful mutation. Discard the connection.
            await self.close()
            if request in MUTATIONS:
                raise ObsError("STATE_UNKNOWN") from None
            raise
        except ObsError:
            raise
        except Exception:
            await self.close()
            raise ObsError("STATE_UNKNOWN" if request in MUTATIONS else "OBS_UNAVAILABLE") from None
        finally:
            self.pending.pop(request_id, None)
            if future.done() and not future.cancelled():
                future.exception()
            else:
                future.cancel()

    async def close(self) -> None:
        if self.reader and self.reader is not asyncio.current_task():
            self.reader.cancel()
            with suppress(asyncio.CancelledError):
                await self.reader
        if self.socket:
            await self.socket.close()
        self.reader = None
        self.socket = None
        self.requests = frozenset()
        self.version = {}
        self.retired_stops.clear()
