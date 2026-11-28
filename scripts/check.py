"""Build and test the installed wheel, including -I integration tests."""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COMMANDS = [
    [sys.executable, "-I", "-m", "build", "--wheel", "--no-isolation"],
    [sys.executable, "-I", "-m", "pip", "install", "--no-deps", "--no-index",
     "--force-reinstall", "dist/secure_obs_mcp-0.1.0a1-py3-none-any.whl"],
    [sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-v"],
    [sys.executable, "-I", "-m", "ruff", "check", "src", "tests", "scripts"],
    ["git", "diff", "--check"],
]

if __name__ == "__main__":
    for command in COMMANDS:
        subprocess.run(command, cwd=ROOT, check=True)
