"""Local Windows generic credential access; never exposed as an MCP tool."""

import os

from secure_obs_mcp.errors import ObsError

CREDENTIAL_NAME = "secure-obs-mcp/127.0.0.1:4455"


def _store():
    if os.name != "nt":
        raise ObsError("AUTH_REQUIRED")
    import win32cred

    return win32cred


def read_password() -> str:
    try:
        record = _store().CredRead(CREDENTIAL_NAME, 1)
        password = record["CredentialBlob"].decode("utf-16-le")
        if not password:
            raise ObsError("AUTH_REQUIRED")
        return password
    except ObsError:
        raise
    except Exception:
        raise ObsError("AUTH_REQUIRED") from None


def register_password(password: str) -> None:
    if not password or len(password.encode("utf-16-le")) > 2560:
        raise ObsError("INVALID_ARGUMENT")
    try:
        _store().CredWrite({
            "Type": 1, "TargetName": CREDENTIAL_NAME,
            "UserName": "secure-obs-mcp", "CredentialBlob": password,
            "Persist": 2,
        }, 0)
    except Exception:
        raise ObsError("AUTH_FAILED") from None


def delete_password() -> None:
    try:
        _store().CredDelete(CREDENTIAL_NAME, 1)
    except Exception:
        raise ObsError("AUTH_REQUIRED") from None
