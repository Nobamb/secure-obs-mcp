"""Human-only local setup. No password command-line argument or MCP exposure."""

import argparse
import getpass
from pathlib import Path
import sys

from secure_obs_mcp.credentials import delete_password, register_password
from secure_obs_mcp.errors import ObsError


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Secure OBS credential administration")
    parser.add_argument("action", choices=["credential-set", "credential-delete", "enroll-window"])
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if not sys.stdin.isatty():
            raise ObsError("USER_DENIED")
        if args.action == "enroll-window":
            if not args.config or not args.output:
                raise ObsError("INVALID_ARGUMENT")
            from secure_obs_mcp.enrollment import enroll
            enroll(args.config, args.output)
        elif args.config or args.output:
            raise ObsError("INVALID_ARGUMENT")
        elif args.action == "credential-set":
            password = getpass.getpass("OBS WebSocket password (local only): ")
            if password != getpass.getpass("Repeat password: "):
                raise ObsError("INVALID_ARGUMENT")
            register_password(password)
            del password
        else:
            delete_password()
        print("OK")
    except (ObsError, ValueError, OSError, KeyError) as error:
        print(error.code if isinstance(error, ObsError) else "INVALID_ARGUMENT", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
