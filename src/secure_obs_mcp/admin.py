"""Human-only local setup. No password command-line argument or MCP exposure."""

import argparse
import getpass
from pathlib import Path
import sys

from secure_obs_mcp.credentials import delete_password, register_password
from secure_obs_mcp.errors import ObsError


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Secure OBS credential and target administration")
    parser.add_argument("action", choices=["credential-set", "credential-delete", "enroll-window", "rebind-window"])
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--target-id")
    args = parser.parse_args()
    try:
        if not sys.stdin.isatty():
            raise ObsError("USER_DENIED")
        if args.action in {"enroll-window", "rebind-window"}:
            if not args.config or not args.output or (args.target_id is not None) != (args.action == "rebind-window"):
                raise ObsError("INVALID_ARGUMENT")
            from secure_obs_mcp.enrollment import enroll, rebind
            if args.action == "rebind-window":
                rebind(args.config, args.output, args.target_id)
            else:
                enroll(args.config, args.output)
        elif args.config or args.output or args.target_id is not None:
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
        result = error.result() if isinstance(error, ObsError) else {"code": "INVALID_ARGUMENT"}
        print(result["code"], file=sys.stderr)
        if "reason" in result:
            print(result["reason"], result["message"], sep="\n", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
