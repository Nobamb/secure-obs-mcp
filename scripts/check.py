"""Build and test the installed wheel, including -I integration tests."""

from pathlib import Path
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
COMMANDS = [
    [sys.executable, "-I", "-m", "build", "--wheel", "--no-isolation"],
    [sys.executable, "-I", "-m", "pip", "install", "--no-deps", "--no-index",
     "--force-reinstall", f"dist/secure_obs_mcp-{VERSION}-py3-none-any.whl"],
    [sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-v"],
    [sys.executable, "-I", "-m", "ruff", "check", "src", "tests", "scripts"],
    ["git", "diff", "--check"],
]

if __name__ == "__main__":
    for command in COMMANDS:
        subprocess.run(command, cwd=ROOT, check=True)
