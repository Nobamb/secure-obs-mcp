"""Loopback synthetic peer. Always uses an ephemeral port, never real OBS."""

import json

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from secure_obs_mcp.obs_client import auth_response
from secure_obs_mcp.policy import EMPTY_RPCS, INPUT_RPCS, SCENE_RPCS


class FakeObs:
    def __init__(self):
        self.calls = []
        self.identifies = []
        self.authenticate = True
        self.wrong_id = False
        self.password = "synthetic-password"
        self.responses = {}
        self.active = False
        self.paused = False
        self.output_bytes = 0
        self.available = sorted(EMPTY_RPCS | INPUT_RPCS | SCENE_RPCS | {
            "GetSourceScreenshot", "GetSourceFilterList", "GetInputDefaultSettings",
            "GetProfileParameter"})
        self.connections = set()

    async def __aenter__(self):
        self.server = await serve(self.handle, "127.0.0.1", 0,
                                  subprotocols=["obswebsocket.json"], compression=None)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *args):
        self.server.close()
        await self.server.wait_closed()

    async def dial(self, *, png):
        return await connect(f"ws://127.0.0.1:{self.port}", proxy=None, compression=None,
                             subprotocols=["obswebsocket.json"],
                             max_size=(44 if png else 1) * 1024**2, close_timeout=1)

    async def event(self, socket, state, path=None):
        data = {"outputState": "OBS_WEBSOCKET_OUTPUT_" + state,
                "outputActive": state in {"STARTED", "RESUMED"}}
        if path:
            data["outputPath"] = path
        await socket.send(json.dumps({"op": 5, "d": {"eventType": "RecordStateChanged",
            "eventIntent": 64, "eventData": data}}))

    async def handle(self, socket):
        self.connections.add(socket)
        hello = {"rpcVersion": 1}
        if self.authenticate:
            hello["authentication"] = {"salt": "synthetic-salt", "challenge": "synthetic-challenge"}
        try:
            await socket.send(json.dumps({"op": 0, "d": hello}))
            raw = await socket.recv()
            identify = json.loads(raw)["d"]
            self.identifies.append(identify)
            expected = auth_response(self.password, "synthetic-salt", "synthetic-challenge")
            if identify.get("authentication") != expected:
                await socket.close(code=4009)
                return
            await socket.send(json.dumps({"op": 2, "d": {"negotiatedRpcVersion": 1}}))
            async for raw in socket:
                data = json.loads(raw)["d"]
                request = data["requestType"]
                self.calls.append((request, data.get("requestData", {})))
                responses = {
                    "GetVersion": {"obsVersion": "33.0.3", "obsWebSocketVersion": "5.6.3",
                                   "rpcVersion": 1, "availableRequests": self.available},
                    "GetRecordStatus": {"outputActive": self.active, "outputPaused": self.paused,
                                        "outputBytes": self.output_bytes},
                    "GetStreamStatus": {"outputActive": False},
                    "GetVirtualCamStatus": {"outputActive": False},
                }
                response = self.responses.get(request, responses.get(request, {}))
                if callable(response):
                    response = await response(socket, data)
                if response is None:
                    continue
                await socket.send(json.dumps({"op": 7, "d": {
                    "requestType": request,
                    "requestId": "wrong" if self.wrong_id else data["requestId"],
                    "requestStatus": {"result": True, "code": 100}, "responseData": response}}))
        except Exception:
            pass
        finally:
            self.connections.discard(socket)
