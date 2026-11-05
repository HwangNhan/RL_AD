"""A stable identity for an OS process, so a recorded PID is only ever acted on while it is still the same process.

A PID alone can be recycled after the worker exits. The start token is the process creation time (Windows) or the
kernel start tick (Linux); two processes that share a PID never share it. Returns None when the process is gone
or cannot be inspected, and callers must treat None as "not ours".
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import time

ENDED_STATES = frozenset({'Z', 'X', 'x'})   # zombie / dead: the /proc entry outlives the process until the parent reaps it


def wait_for_token(pid, timeout=2.0, interval=0.02, alive=None):
    """The token of a process just started, waiting a bounded time for it to become inspectable. None when it never does,
    or as soon as `alive()` says the process has already gone."""
    if not isinstance(pid, int) or pid <= 0:
        return None
    deadline = time.monotonic() + timeout
    while True:
        token = start_token(pid)
        if token is not None or (alive is not None and not alive()) or time.monotonic() >= deadline:
            return token
        time.sleep(interval)


def start_token(pid):
    if not isinstance(pid, int) or pid <= 0:
        return None
    try:
        if sys.platform == 'win32':
            return _windows(pid)
        return _posix(pid)
    except (OSError, ValueError):
        return None


def _windows(pid):
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:  # STILL_ACTIVE
            return None
        created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not kernel32.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel),
                                        ctypes.byref(user)):
            return None
        return (created.dwHighDateTime << 32) | created.dwLowDateTime
    finally:
        kernel32.CloseHandle(handle)


def _posix(pid):
    try:
        with open(f'/proc/{pid}/stat', encoding='utf-8') as handle:
            fields = handle.read().rsplit(')', 1)[1].split()
        return None if fields[0] in ENDED_STATES else int(fields[19])  # starttime, in clock ticks since boot
    except FileNotFoundError:
        pass
    except (OSError, IndexError, ValueError):
        return None
    out = subprocess.run(['ps', '-o', 'lstart=', '-p', str(pid)], capture_output=True, text=True, timeout=5)
    text = out.stdout.strip()
    # hash() is randomised per interpreter, so a digest keeps the token comparable across API restarts
    return int(hashlib.sha256(text.encode()).hexdigest()[:15], 16) if out.returncode == 0 and text else None
