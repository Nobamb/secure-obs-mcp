"""Validated tool dispatch. The adapter exposes metadata, never OBS payloads."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from contextvars import ContextVar
import re
import time

from secure_obs_mcp import __version__
from secure_obs_mcp.audit import Audit
from secure_obs_mcp.capture import Capture
from secure_obs_mcp.config import Config
from secure_obs_mcp.consent import Consent, display_text
from secure_obs_mcp.credentials import read_password
from secure_obs_mcp.errors import ObsError, success
from secure_obs_mcp.lock import ControllerLock
from secure_obs_mcp.obs_client import ObsClient
from secure_obs_mcp.policy import RpcPolicy
from secure_obs_mcp.output_profile import OutputProfile
from secure_obs_mcp.recorder import Recorder
from secure_obs_mcp.results import Results
from secure_obs_mcp.storage import Storage
from secure_obs_mcp.targets import Targets


def require_bool(data: dict, key: str) -> bool:
    value = data.get(key)
    if type(value) is not bool:
        raise ObsError("STATE_UNKNOWN")
    return value


class Application:
    def __init__(self, config: Config | None):
        self.config = config
        self.policy = RpcPolicy(config)
        self.obs = ObsClient(self.policy, read_password)
        self.consent = Consent()
        self.operation_busy = False
        self.prepare_lock = asyncio.Lock()
        self.ready = False
        self.controller = ControllerLock()
        self.control_users = 0
        self.release_task: asyncio.Task | None = None
        self.storage_tasks: set[asyncio.Task] = set()
        self.closing = False
        self.approved = ContextVar("approved", default=False)
        self.tool_deadline = ContextVar("tool_deadline", default=None)
        self.recorder = None
        self.audit = None
        self.retention_task = None
        if config:
            self.storage = Storage(config.storage)
            self.targets = Targets(config, self.obs)
            self.profile = OutputProfile(self.obs, self.storage)
            self.results = Results(self.storage)
            self.recorder = Recorder(config, self.obs, self.targets, self.storage, self.profile, self.results)
            self.recorder.on_control_change = self.release_when_idle
            self.capture = Capture(self.obs, self.targets, self.storage, self.recorder.capture_allowed,
                                   write=self.storage_io)

    @asynccontextmanager
    async def control(self) -> AsyncIterator[None]:
        while self.release_task:
            await asyncio.shield(self.release_task)
        if self.closing:
            raise ObsError("BUSY")
        if self.controller.handle is None:
            self.controller.acquire()
        self.control_users += 1
        try:
            yield
        finally:
            self.control_users -= 1
            self.release_when_idle()
            if self.release_task:
                await asyncio.shield(self.release_task)

    def release_when_idle(self) -> None:
        if (self.closing or self.release_task or self.controller.handle is None
                or self.control_users or self.storage_tasks
                or (self.recorder and self.recorder.retains_control)):
            return
        self.release_task = asyncio.create_task(self._release_control())

    async def _release_control(self) -> None:
        try:
            # Close the old OBS event stream before allowing another recorder to start.
            await self.obs.close()
            if self.recorder:
                await self.recorder.drain()
        finally:
            self.ready = False  # Another client may update the on-disk results.
            self.controller.close()
            self.release_task = None

    async def storage_io[T](self, operation: Callable[..., T], *args) -> T:
        # Worker threads can finish a write even after the tool is cancelled.
        task = asyncio.create_task(asyncio.to_thread(operation, *args))
        self.storage_tasks.add(task)

        def done(completed: asyncio.Task) -> None:
            self.storage_tasks.discard(completed)
            if not completed.cancelled():
                completed.exception()
            self.release_when_idle()

        task.add_done_callback(done)
        return await asyncio.shield(task)

    async def prepare(self) -> None:
        if not self.config:
            raise ObsError("TARGET_NOT_ALLOWED")
        async with self.prepare_lock:
            if not self.ready:
                await asyncio.to_thread(self.storage.check)
                await self.storage_io(self.results.load)
                self.audit = Audit(self.storage)
                self.ready = True
                if not self.retention_task:
                    self.retention_task = asyncio.create_task(self._expire_results())

    async def _expire_results(self) -> None:
        while True:
            await asyncio.sleep(60)
            try:
                async with self.control():
                    await self.prepare()
                    await self.storage_io(self.results.expire)
            except Exception:
                self.ready = False

    @staticmethod
    def version_text(value: str) -> str:
        return value if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,3}){1,3}", value) else "unverified"

    async def status(self) -> dict:
        try:
            await self.obs.connect()
            record = await self.obs.request("GetRecordStatus")
            stream = await self.obs.request("GetStreamStatus")
            virtual = await self.obs.request("GetVirtualCamStatus")
            version = self.obs.version
            setup = {}
            try:
                if not self.config or not self.config.targets:
                    raise ObsError("TARGET_NOT_ALLOWED")
                program = await self.obs.request("GetCurrentProgramScene")
                target = next((item for item in self.config.targets
                               if item.scene_uuid == program.get("sceneUuid")), None)
                if target is None:
                    await self.targets.verify_context()
                    raise ObsError("TARGET_CHANGED", reason="PROGRAM_SCENE_MISMATCH")
                await self.targets.verify(target, idle=True)
                await self.profile.verify()
            except ObsError as error:
                setup = {f"setup_{key}": value for key, value in error.result().items() if key != "ok"}
            return success(server_version=__version__, connected=True, available=True,
                           obs_version=self.version_text(version["obsVersion"]),
                           obs_websocket_version=self.version_text(version["obsWebSocketVersion"]), rpc_version=1,
                           recording=require_bool(record, "outputActive"),
                           paused=require_bool(record, "outputPaused"),
                           streaming=require_bool(stream, "outputActive"),
                           virtual_camera=require_bool(virtual, "outputActive"), policy_ready=not setup, **setup)
        except ObsError as error:
            return {**error.result(), "server_version": __version__, "connected": False,
                    "available": False, "policy_ready": False}

    async def call(self, name: str, arguments: dict) -> dict:
        self.approved.set(False)
        if name == "obs_list_targets":
            return success(targets=[{"target_id": t.id, "label": display_text(t.label)}
                                    for t in self.config.targets] if self.config else [])
        if name == "obs_status":
            return await self.status()
        await self.prepare()
        if name == "obs_record_status" and "session_id" in arguments:
            return self.recorder.status(arguments["session_id"])
        if name == "obs_record_stop":
            return await self.recorder.stop(arguments["session_id"])
        await self.obs.connect()
        if name == "obs_record_status":
            status = await self.obs.request("GetRecordStatus")
            return success(recording=require_bool(status, "outputActive"),
                           paused=require_bool(status, "outputPaused"))
        if name in {"obs_record_pause", "obs_record_resume"}:
            return await self.recorder.pause(arguments["session_id"], resume=name == "obs_record_resume")
        if name in {"obs_select_target", "obs_screenshot", "obs_record_start"}:
            if self.operation_busy:
                raise ObsError("BUSY")
            self.operation_busy = True
            try:
                target = self.config.target(arguments["target_id"])
                idle = name != "obs_screenshot"
                state = await self.targets.verify(target, active=name != "obs_select_target", idle=idle)
                record = await self.targets.outputs(idle=idle)
                if name == "obs_screenshot":
                    self.recorder.capture_allowed(target.id, record["outputActive"], state)
                if name == "obs_record_start":
                    await self.profile.verify()
                token = await self.consent.request(name, arguments, state, label=target.label,
                    destination=str(self.storage.root), window_title=self.targets.approval_title(target.id),
                    timeout_seconds=max(0, self.tool_deadline.get() - time.monotonic())
                    if self.tool_deadline.get() is not None else 60,
                    seconds=arguments.get("duration_seconds", self.config.policy.max_record_seconds)
                    if name == "obs_record_start" else None)
                self.approved.set(True)
                if name == "obs_screenshot":
                    return await self.capture.take(target, arguments, token, state)
                if name == "obs_record_start":
                    return await self.recorder.start(target, arguments, token, state)
                verified = await self.targets.verify(target, active=False, idle=True)
                if verified != state:
                    raise ObsError("TARGET_CHANGED", reason="TARGET_STATE_CHANGED")
                await self.obs.request("SetCurrentProgramScene", {"sceneUuid": target.scene_uuid},
                                      guard=lambda: token.consume(name, arguments, verified))
                try:
                    await self.targets.await_selected(target)
                except TimeoutError:
                    raise ObsError("TARGET_CHANGED", reason="TRANSITION_MISMATCH") from None
                selected = await self.targets.verify(target, idle=True)
                if selected != {**verified, "program": selected["program"]}:
                    raise ObsError("TARGET_CHANGED", reason="TARGET_STATE_CHANGED")
                return success(target_id=target.id)
            finally:
                self.operation_busy = False
        raise ObsError("UNSUPPORTED_RPC")

    async def close(self) -> None:
        self.closing = True
        try:
            if self.retention_task:
                self.retention_task.cancel()
                with suppress(asyncio.CancelledError):
                    await self.retention_task
            if self.release_task:
                await self.release_task
            if self.recorder:
                await self.recorder.close()
            if self.consent:
                await self.consent.aclose()
            await self.obs.close()
        finally:
            try:
                await asyncio.gather(*self.storage_tasks, return_exceptions=True)
            finally:
                self.controller.close()
