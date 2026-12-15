"""PNG verification runs off the control connection and event loop."""

import asyncio
import base64
import binascii
from io import BytesIO
import struct
import zlib

from PIL import Image

from secure_obs_mcp.config import Target
from secure_obs_mcp.errors import ObsError, success
from secure_obs_mcp.obs_client import ObsClient

MAX_PNG = 32 * 1024**2
MAX_BASE64 = 4 * ((MAX_PNG + 2) // 3)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def validate_png(uri: str) -> tuple[bytes, int, int]:
    try:
        prefix = "data:image/png;base64,"
        if not isinstance(uri, str) or not uri.startswith(prefix):
            raise ValueError
        encoded = uri[len(prefix):]
        if len(encoded) > MAX_BASE64:
            raise ValueError
        data = base64.b64decode(encoded, validate=True)
        if len(data) > MAX_PNG or not data.startswith(PNG_SIGNATURE):
            raise ValueError
        offset = 8
        kinds = []
        while offset < len(data):
            size, kind = struct.unpack_from(">I4s", data, offset)
            end = offset + 12 + size
            if end > len(data):
                raise ValueError
            payload = data[offset + 8:end - 4]
            crc = struct.unpack_from(">I", data, end - 4)[0]
            if zlib.crc32(kind + payload) != crc or kind == b"acTL":
                raise ValueError
            kinds.append(kind)
            offset = end
            if kind == b"IEND":
                if size != 0 or offset != len(data):
                    raise ValueError
                break
        if (not kinds or kinds[0] != b"IHDR" or kinds[-1] != b"IEND"
                or kinds.count(b"IHDR") != 1 or b"IDAT" not in kinds):
            raise ValueError
        with Image.open(BytesIO(data)) as image:
            width, height = image.size
            if image.format != "PNG" or not 1 <= width <= 4096 or not 1 <= height <= 4096:
                raise ValueError
            image.verify()
        with Image.open(BytesIO(data)) as image:
            image.load()
        return data, width, height
    except (ValueError, TypeError, OSError, SyntaxError, struct.error, binascii.Error,
            Image.DecompressionBombError):
        raise ObsError("INVALID_IMAGE") from None


class Capture:
    def __init__(self, control: ObsClient, targets, storage, recording_guard, *, write=asyncio.to_thread):
        self.control = control
        self.targets = targets
        self.storage = storage
        self.recording_guard = recording_guard
        self.write = write

    async def take(self, target: Target, arguments: dict, token, approved_state: dict) -> dict:
        if "GetSourceScreenshot" not in self.control.requests:
            raise ObsError("UNSUPPORTED_RPC")
        png = ObsClient(self.control.policy, self.control.password, png=True)
        try:
            await png.connect()
            state = await self.targets.verify(target)
            if state != approved_state:
                raise ObsError("TARGET_CHANGED", reason="TARGET_STATE_CHANGED")
            record = await self.targets.outputs()
            self.recording_guard(target.id, record["outputActive"], state)
            data = {"sourceUuid": target.source_uuid, "imageFormat": "png"}
            if "width" in arguments:
                data["imageWidth"] = arguments["width"]
            def guard():
                self.recording_guard(target.id, record["outputActive"], state)
                token.consume("obs_screenshot", arguments, state)

            response = await png.request("GetSourceScreenshot", data, guard=guard)
        finally:
            await png.close()
        payload, width, height = await asyncio.to_thread(validate_png, response.get("imageData"))
        state = await self.targets.verify(target)
        if state != approved_state:
            raise ObsError("TARGET_CHANGED", reason="TARGET_STATE_CHANGED")
        record = await self.targets.outputs()
        self.recording_guard(target.id, record["outputActive"], state)
        path, size = await self.write(self.storage.save_png, payload)
        return success("SCREENSHOT_SAVED", target_id=target.id, relative_path=path,
                       width=width, height=height, bytes=size)
