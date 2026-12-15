"""Continuously observed ownership, independent watchdog and terminal results."""

import asyncio
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
import time
from uuid import uuid4

from secure_obs_mcp.config import Config, Target
from secure_obs_mcp.errors import ObsError, success
from secure_obs_mcp.storage import canonical
from secure_obs_mcp.targets import bool_field

OWNED_STATES = {"RECORDING", "PAUSED"}
ACTIVE_STATES = {"STARTING", "RECORDING", "PAUSED", "STOPPING", "FINALIZING"}
PAUSE_EVENT_TIMEOUT = 5.0
STOP_EVENT_TIMEOUT = 5.0
STOP_STATUS_TIMEOUT = 5.0
STOP_STATUS_INTERVAL = 0.05


@dataclass
class Session:
    id: str
    target: Target
    duration: int
    generation: int
    state: str = "STARTING"
    owned: bool = False
    sent: bool = False
    deadline: float = 0
    deadline_utc: str = ""
    approved_state: dict = field(default_factory=dict)
    before: set = field(default_factory=set)
    started: asyncio.Event = field(default_factory=asyncio.Event)
    stopped: asyncio.Event = field(default_factory=asyncio.Event)
    start_events: int = 0
    event_path: str | None = None
    response_path: str | None = None
    reason: str = "USER_STOP"
    stop_requested: bool = False
    pause_expected: str | None = None
    pause_changed: asyncio.Event = field(default_factory=asyncio.Event)
    output_bytes: int = 0
    result: dict | None = None
    ended: float = 0
    path_conflict: bool = False


class Recorder:
    def __init__(self, config: Config, obs, targets, storage, profile, results,
                 *, clock=time.monotonic):
        self.config = config
        self.obs = obs
        self.targets = targets
        self.storage = storage
        self.profile = profile
        self.results = results
        self.clock = clock
        self.sessions: dict[str, Session] = {}
        self.current: Session | None = None
        self.tasks: set[asyncio.Task] = set()
        self.watchdog: asyncio.Task | None = None
        self.safety_task: asyncio.Task | None = None
        self.start_task: asyncio.Task | None = None
        self.closing = False
        self.on_control_change: Callable[[], None] = lambda: None
        self.obs.on_event = self.on_event
        self.obs.on_disconnect = self.disconnected

    def background(self, coroutine) -> asyncio.Task:
        task = asyncio.create_task(coroutine)
        self.tasks.add(task)

        def done(completed):
            self.tasks.discard(completed)
            if not completed.cancelled():
                completed.exception()
            self.on_control_change()

        task.add_done_callback(done)
        return task

    @property
    def retains_control(self) -> bool:
        return bool((self.current and self.current.state in ACTIVE_STATES)
                    or any(not task.done() for task in self.tasks))

    async def drain(self) -> None:
        while self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)

    def disconnected(self) -> None:
        session = self.current
        if session and session.state in ACTIVE_STATES and session.state != "FINALIZING":
            self.unknown(session)

    def unknown(self, session: Session) -> None:
        session.owned = False
        session.state = "UNKNOWN"
        session.started.set()
        session.stopped.set()
        session.pause_changed.set()
        self.on_control_change()

    def on_event(self, event: dict) -> None:
        session = self.current
        if not session or session.state in {"UNKNOWN", "FINISHED"}:
            return
        if session.state == "FINALIZING":
            data = event.get("eventData", {})
            if data.get("outputState") == "OBS_WEBSOCKET_OUTPUT_STOPPED" and data.get("outputPath"):
                path = data["outputPath"]
                if not isinstance(path, str) or (session.event_path and canonical(path) != canonical(session.event_path)):
                    session.path_conflict = True
                else:
                    session.event_path = path
            return
        if session.generation != self.obs.generation or not session.sent:
            self.unknown(session)
            return
        data = event.get("eventData", {})
        state = data.get("outputState")
        if state == "OBS_WEBSOCKET_OUTPUT_STARTED":
            if session.state != "STARTING" or data.get("outputActive") is not True:
                self.unknown(session)
            else:
                session.start_events += 1
                if session.start_events != 1:
                    self.unknown(session)
                session.started.set()
        elif state == "OBS_WEBSOCKET_OUTPUT_STOPPED":
            if not session.owned or data.get("outputActive") is not False:
                self.unknown(session)
                return
            path = data.get("outputPath")
            if path is not None and (not isinstance(path, str) or not path):
                self.unknown(session)
                return
            session.event_path = path
            if session.stopped.is_set():
                self.unknown(session)
                return
            session.stopped.set()
            if not session.stop_requested:
                session.reason = "OBS_STOPPED"
                session.ended = self.clock()
                session.state = "STOPPING"
                self.background(self._finish(session))
        elif state in {"OBS_WEBSOCKET_OUTPUT_PAUSED", "OBS_WEBSOCKET_OUTPUT_RESUMED"}:
            expected = "PAUSED" if state.endswith("PAUSED") else "RECORDING"
            # The event's active flag is derived from the transition, not from GetRecordStatus.
            if session.pause_expected != expected or data.get("outputActive") is not (expected == "RECORDING"):
                self.unknown(session)
            else:
                session.pause_changed.set()
        elif state == "OBS_WEBSOCKET_OUTPUT_STOPPING":
            if not session.owned:
                self.unknown(session)
        elif state == "OBS_WEBSOCKET_OUTPUT_STARTING":
            if session.state != "STARTING":
                self.unknown(session)
        else:
            self.unknown(session)

    def view(self, session: Session) -> dict:
        if session.state == "UNKNOWN":
            return {**ObsError("STATE_UNKNOWN").result(), "session_id": session.id, "state": "UNKNOWN"}
        if session.result:
            return dict(session.result)
        return success("FINALIZING" if session.state == "FINALIZING" else "OK",
                       session_id=session.id, state=session.state, deadline_utc=session.deadline_utc)

    def status(self, session_id: str) -> dict:
        suspect = self.sessions.get(session_id)
        if suspect and suspect.path_conflict:
            return self.view(suspect)
        result = self.results.get(session_id)
        if result:
            return result
        session = self.sessions.get(session_id)
        if session:
            return self.view(session)
        raise ObsError("SESSION_NOT_FOUND")

    def ensure_owned(self, session: Session, states=OWNED_STATES) -> None:
        if session.state == "UNKNOWN" or session.generation != self.obs.generation or not self.obs.connected:
            raise ObsError("STATE_UNKNOWN")
        if session is not self.current or not session.owned or session.state not in states:
            raise ObsError("RECORDING_NOT_OWNED")

    def capture_allowed(self, target_id: str, active: bool, state: dict) -> None:
        session = self.current
        if session and session.state == "UNKNOWN":
            raise ObsError("STATE_UNKNOWN")
        if active:
            if not session:
                raise ObsError("RECORDING_NOT_OWNED")
            self.ensure_owned(session)
            if session.target.id != target_id:
                raise ObsError("RECORDING_NOT_OWNED")
            if state != session.approved_state:
                raise ObsError("TARGET_CHANGED", reason="TARGET_STATE_CHANGED")

    async def start(self, target: Target, arguments: dict, token, approved_state: dict) -> dict:
        if self.closing or (self.current and self.current.state in ACTIVE_STATES):
            raise ObsError("BUSY")
        duration = arguments.get("duration_seconds", self.config.policy.max_record_seconds)
        if type(duration) is not int or not 1 <= duration <= self.config.policy.max_record_seconds:
            raise ObsError("INVALID_ARGUMENT")
        await self.targets.outputs(idle=True)
        await self.profile.verify()
        before = await asyncio.to_thread(self.storage.snapshot_recordings)
        if await asyncio.to_thread(self.storage.free_bytes) <= self.config.storage.min_free_bytes:
            raise ObsError("DISK_LIMIT")
        state = await self.targets.verify(target, idle=True)
        if state != approved_state:
            raise ObsError("TARGET_CHANGED", reason="TARGET_STATE_CHANGED")
        # Reservation is synchronous: a competing start cannot pass this point.
        if self.closing or (self.current and self.current.state in ACTIVE_STATES):
            raise ObsError("BUSY")
        session = Session(uuid4().hex, target, duration, self.obs.generation,
                          approved_state=state, before=before)
        self.current = session
        self.sessions[session.id] = session
        while len(self.sessions) > 100:
            self.sessions.pop(next(iter(self.sessions)))
        task = self.background(self._start(session, arguments, token, state))
        self.start_task = task
        if not self.watchdog:
            self.watchdog = asyncio.create_task(self._watch())
        # Once reserved, caller cancellation cannot abandon a sent start.
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if not session.sent:
                token.cancelled.set()
            raise

    async def _start(self, session: Session, arguments: dict, token, state: dict) -> dict:
        def guard():
            if self.current is not session or session.generation != self.obs.generation or session.state != "STARTING":
                raise ObsError("STATE_UNKNOWN")
            token.consume("obs_record_start", arguments, state)

        def sent():
            session.sent = True
            session.deadline = self.clock() + session.duration
            session.deadline_utc = (datetime.now(UTC) + timedelta(seconds=session.duration)).isoformat()

        try:
            await self.obs.request("StartRecord", guard=guard, on_sent=sent)
            await asyncio.wait_for(session.started.wait(), 2)
            status = await self.obs.request("GetRecordStatus")
            if (session.state != "STARTING" or session.start_events != 1
                    or not bool_field(status, "outputActive") or bool_field(status, "outputPaused")
                    or session.generation != self.obs.generation):
                raise ObsError("STATE_UNKNOWN")
            session.owned = True
            session.state = "RECORDING"
            return self.view(session)
        except Exception as error:
            if session.sent:
                self.unknown(session)
                return self.view(session)
            self.sessions.pop(session.id, None)
            self.current = None
            if isinstance(error, ObsError):
                raise
            raise ObsError("STATE_UNKNOWN") from None

    async def pause(self, session_id: str, *, resume=False) -> dict:
        session = self.sessions.get(session_id)
        if not session:
            raise ObsError("SESSION_NOT_FOUND")
        self.ensure_owned(session, {"PAUSED"} if resume else {"RECORDING"})
        if await self.targets.verify(session.target) != session.approved_state:
            raise ObsError("TARGET_CHANGED", reason="TARGET_STATE_CHANGED")
        expected = "RECORDING" if resume else "PAUSED"
        if session.pause_expected:
            raise ObsError("BUSY")
        session.pause_expected = expected
        session.pause_changed.clear()
        try:
            await self.obs.request("ResumeRecord" if resume else "PauseRecord",
                                   guard=lambda: self.ensure_owned(session))
            with suppress(TimeoutError):
                await asyncio.wait_for(session.pause_changed.wait(), PAUSE_EVENT_TIMEOUT)
            status = await self.obs.request("GetRecordStatus")
            if session.state in {"STOPPING", "FINALIZING", "FINISHED"}:
                return self.view(session)
            self.ensure_owned(session)
            if not bool_field(status, "outputActive"):
                raise ObsError("STATE_UNKNOWN")
            paused = bool_field(status, "outputPaused")
            if not session.pause_changed.is_set() and paused == (session.state == "PAUSED"):
                # OBS can acknowledge an unsupported pause without changing the output.
                return ObsError("UNSUPPORTED_RPC").result()
            if not session.pause_changed.is_set() or paused != (not resume):
                raise ObsError("STATE_UNKNOWN")
            session.state = expected
            return self.view(session)
        except Exception:
            self.unknown(session)
            return self.view(session)
        finally:
            session.pause_expected = None

    async def stop(self, session_id: str, reason="USER_STOP") -> dict:
        suspect = self.sessions.get(session_id)
        if suspect and suspect.path_conflict:
            return self.view(suspect)
        previous = self.results.get(session_id)
        if previous:
            return previous
        session = self.sessions.get(session_id)
        if not session:
            raise ObsError("SESSION_NOT_FOUND")
        if session.result or session.state in {"STOPPING", "FINALIZING", "UNKNOWN"}:
            return self.view(session)
        self.ensure_owned(session)
        # Set STOPPING before yielding, so manual and watchdog stops coalesce.
        session.state = "STOPPING"
        session.stop_requested = True
        session.reason = reason
        session.ended = self.clock()
        return await asyncio.shield(self.background(self._stop(session)))

    async def _stop(self, session: Session) -> dict:
        def late_response(response: dict):
            path = response.get("outputPath")
            if not isinstance(path, str) or not path:
                session.path_conflict = True
            else:
                session.response_path = path
                if session.event_path and canonical(path) != canonical(session.event_path):
                    session.path_conflict = True
            if session.path_conflict and session.state == "FINISHED":
                session.result = self.file_failure(session)
                self.sessions[session.id] = session
                self.background(asyncio.to_thread(self.results.put, session.result))

        try:
            response = await self.obs.request("StopRecord",
                guard=lambda: self.ensure_owned(session, {"STOPPING"}),
                terminal_event=session.stopped, late_stop=late_response)
            path = response.get("outputPath")
            if path is not None and (not isinstance(path, str) or not path):
                raise ObsError("FILE_NOT_FINALIZED")
            session.response_path = path
            # OBS can acknowledge StopRecord before the frontend reports STOPPED.
            await asyncio.wait_for(session.stopped.wait(), STOP_EVENT_TIMEOUT)
            return await self._finish(session)
        except Exception:
            self.unknown(session)
            return self.view(session)

    @staticmethod
    def file_failure(session: Session) -> dict:
        return {**ObsError("FILE_NOT_FINALIZED").result(), "session_id": session.id,
                "state": "FINISHED", "end_reason": session.reason, "playback_verified": False}

    async def _finish(self, session: Session) -> dict:
        try:
            # The frontend can report STOPPED before the recording output is inactive.
            async with asyncio.timeout(STOP_STATUS_TIMEOUT):
                while session.state != "UNKNOWN" and session.generation == self.obs.generation:
                    status = await self.obs.request("GetRecordStatus")
                    if session.state == "UNKNOWN" or session.generation != self.obs.generation:
                        raise ObsError("STATE_UNKNOWN")
                    if not bool_field(status, "outputActive"):
                        break
                    await asyncio.sleep(STOP_STATUS_INTERVAL)
                else:
                    raise ObsError("STATE_UNKNOWN")
        except Exception:
            self.unknown(session)
            return self.view(session)
        session.state = "FINALIZING"
        session.owned = False
        try:
            paths = [p for p in (session.event_path, session.response_path) if p]
            if not paths or len({canonical(p) for p in paths}) != 1:
                raise ObsError("FILE_NOT_FINALIZED")
            relative, size = await self.storage.finalize_mkv(paths[0], session.before)
            if session.path_conflict or (session.event_path and canonical(session.event_path) != canonical(paths[0])):
                raise ObsError("FILE_NOT_FINALIZED")
            result = success("RECORDING_FINISHED", session_id=session.id, state="FINISHED",
                end_reason=session.reason, relative_path=relative, bytes=size,
                limit_exceeded=(size > self.config.storage.max_record_bytes
                                or session.output_bytes > self.config.storage.max_record_bytes
                                or session.ended > session.deadline), playback_verified=False)
        except Exception:
            result = self.file_failure(session)
        try:
            await asyncio.to_thread(self.results.put, result)
        except Exception:
            self.unknown(session)
            return self.view(session)
        session.result = result
        session.state = "FINISHED"
        self.sessions.pop(session.id, None)
        return dict(result)

    async def tick(self) -> None:
        session = self.current
        if not session or not session.owned or session.state not in OWNED_STATES:
            return
        if self.clock() >= session.deadline:
            self.background(self.stop(session.id, "TIME_LIMIT"))
        elif not self.safety_task or self.safety_task.done():
            self.safety_task = self.background(self._check_safety(session))

    async def _check_safety(self, session: Session) -> None:
        try:
            status = await self.obs.request("GetRecordStatus")
            if not session.owned or session.state not in OWNED_STATES:
                return
            if (not bool_field(status, "outputActive")
                    or (not session.pause_expected
                        and bool_field(status, "outputPaused") != (session.state == "PAUSED"))):
                self.unknown(session)
                return
            value = status.get("outputBytes")
            if type(value) is not int or value < 0:
                self.unknown(session)
                return
            session.output_bytes = value
            if value >= self.config.storage.max_record_bytes:
                await self.stop(session.id, "SIZE_LIMIT")
                return
            if await asyncio.to_thread(self.storage.free_bytes) <= self.config.storage.min_free_bytes:
                await self.stop(session.id, "DISK_LOW")
                return
            state = await self.targets.verify(session.target)
            await self.profile.verify()
            if state != session.approved_state:
                raise ObsError("TARGET_CHANGED")
        except Exception:
            if session.owned and session.state in OWNED_STATES:
                if self.obs.connected:
                    await self.stop(session.id, "SAFETY_CHANGE")
                else:
                    self.unknown(session)

    async def _watch(self) -> None:
        while True:
            await asyncio.sleep(1)
            await self.tick()

    async def close(self) -> None:
        self.closing = True
        try:
            # A shielded start can become owned while shutdown is waiting.
            # Keep supervision until that transaction settles, then recheck ownership.
            if self.start_task and not self.start_task.done():
                with suppress(Exception):
                    await asyncio.shield(self.start_task)
            if self.current and self.current.owned and self.current.state in OWNED_STATES:
                await self.stop(self.current.id, "SERVER_SHUTDOWN")
            await self.drain()
        finally:
            if self.watchdog:
                self.watchdog.cancel()
                with suppress(asyncio.CancelledError):
                    await self.watchdog
