"""Isolated stdio entry point."""


def main() -> None:
    from secure_obs_mcp.server import run

    run()


if __name__ == "__main__":
    main()
