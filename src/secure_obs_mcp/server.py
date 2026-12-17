"""Official MCP SDK v2 stdio server; no HTTP transport is exposed."""

import asyncio
import logging
import json
import os
from pathlib import Path
import sys
import time

import mcp_types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from secure_obs_mcp import __version__
from secure_obs_mcp.application import Application
from secure_obs_mcp.config import load_config
from secure_obs_mcp.errors import ObsError

SCHEMAS = {
    "obs_status": {"type": "object", "properties": {}, "additionalProperties": False},
    "obs_list_targets": {"type": "object", "properties": {}, "additionalProperties": False},
}
TARGET = {"type": "string", "pattern": "^[a-zA-Z0-9_-]{1,64}$"}
SESSION = {"type": "string", "pattern": "^[a-f0-9]{32}$"}
for tool, properties, required in [
    ("obs_select_target", {"target_id": TARGET}, ["target_id"]),
    ("obs_screenshot", {"target_id": TARGET, "width": {"type": "integer", "minimum": 320, "maximum": 1920}}, ["target_id"]),
    ("obs_record_start", {"target_id": TARGET, "duration_seconds": {"type": "integer", "minimum": 1, "maximum": 600}}, ["target_id"]),
    ("obs_record_status", {"session_id": SESSION}, []),
    ("obs_record_pause", {"session_id": SESSION}, ["session_id"]),
    ("obs_record_resume", {"session_id": SESSION}, ["session_id"]),
    ("obs_record_stop", {"session_id": SESSION}, ["session_id"]),
]:
    SCHEMAS[tool] = {"type": "object", "properties": properties,
                     "required": required, "additionalProperties": False}


def validate_arguments(name: str, arguments: dict, config) -> dict:
    import re
    if name not in SCHEMAS or type(arguments) is not dict:
        raise ObsError("INVALID_ARGUMENT")
    schema = SCHEMAS[name]
    if (not set(arguments) <= set(schema["properties"])
            or not set(schema.get("required", [])) <= set(arguments)):
        raise ObsError("INVALID_ARGUMENT")
    for key, value in arguments.items():
        rule = schema["properties"][key]
        if rule["type"] == "integer":
            if type(value) is not int or not rule["minimum"] <= value <= rule["maximum"]:
                raise ObsError("INVALID_ARGUMENT")
            if key == "duration_seconds" and config and value > config.policy.max_record_seconds:
                raise ObsError("INVALID_ARGUMENT")
        elif type(value) is not str or re.fullmatch(rule["pattern"], value) is None:
            raise ObsError("INVALID_ARGUMENT")
    return dict(arguments)


def create_server(app: Application) -> Server:
    enabled = SCHEMAS if app.config else {k: SCHEMAS[k] for k in ("obs_status", "obs_list_targets")}

    async def list_tools(ctx, params) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[types.Tool(name=name, inputSchema=schema)
                                           for name, schema in enabled.items()])

    async def invoke(name: str, arguments: dict) -> dict:
        try:
            app.tool_deadline.set(time.monotonic() + 55)
            async with asyncio.timeout(55):
                result = await app.call(name, arguments)
        except ObsError as error:
            result = error.result()
        except TimeoutError:
            result = ObsError("APPROVAL_TIMEOUT").result() if app.consent and app.consent.dialog_open() else {
                "ok": False, "code": "STATE_UNKNOWN"}
        except Exception:
            result = {"ok": False, "code": "STATE_UNKNOWN"}
        if app.audit:
            try:
                await app.storage_io(app.audit.write, name, app.approved.get(), result)
            except Exception:
                result = {"ok": False, "code": "UNSAFE_PATH"}
        return result

    async def call_tool(ctx, params) -> types.CallToolResult:
        try:
            if params.name not in enabled:
                raise ObsError("INVALID_ARGUMENT")
            arguments = validate_arguments(params.name, {} if params.arguments is None else params.arguments, app.config)
            async with app.control():
                result = await invoke(params.name, arguments)
        except ObsError as error:
            result = error.result()
        except Exception:
            result = {"ok": False, "code": "STATE_UNKNOWN"}
        return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(result))],
                                    structuredContent=result, isError=not result["ok"])

    return Server("secure-obs-mcp", version=__version__, on_list_tools=list_tools,
                  on_call_tool=call_tool)


async def serve() -> None:
    path = Path(os.environ.get("SECURE_OBS_MCP_CONFIG",
                               str(Path(sys.prefix).parent / "config.local.toml")))
    try:
        config = load_config(path)
    except ObsError:
        config = None
    app = Application(config)
    try:
        server = create_server(app)
        async with stdio_server() as (reader, writer):
            await server.run(reader, writer, server.create_initialization_options())
    finally:
        await app.close()


def run() -> None:
    # Third-party exception messages may include protocol data. Never emit them.
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(serve())
    except ObsError as error:
        sys.stderr.write(error.code + "\n")
        raise SystemExit(1) from None
    except (Exception, KeyboardInterrupt):
        raise SystemExit(1) from None
