"""Run real Windows mutex operations under a disposable test name."""

from uuid import uuid4


def isolated_mutex_bootstrap() -> str:
    name = "Local\\SecureObsMcp-Test-" + uuid4().hex
    return f"""\
import win32event
original_create_mutex = win32event.CreateMutex
win32event.CreateMutex = lambda attributes, owner, name: original_create_mutex(
    attributes, owner, {name!r})
"""
