"""Contain one Windows review command, including descendants that outlive the shell."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import subprocess
import sys
import time

# The isolated launcher cannot start project code until the parent has tried to assign it
# to a private job. Assigning an already running shell would race its first child.
_LAUNCH = """import subprocess, sys
if sys.stdin.buffer.read(1) != b'1':
    sys.exit(1)
sys.exit(subprocess.call(sys.argv[1], shell=True, stdin=subprocess.DEVNULL))
"""


def start(command, repo):
    return subprocess.Popen([sys.executable, "-I", "-S", "-c", _LAUNCH, command], cwd=repo,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)


class _Accounting(ctypes.Structure):
    # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION (JobObjectBasicAccountingInformation = 1).
    _fields_ = [("times", ctypes.c_int64 * 4), ("page_faults", wintypes.DWORD),
                ("total", wintypes.DWORD), ("active", wintypes.DWORD), ("terminated", wintypes.DWORD)]


def assign(proc):
    """Use the launcher's existing process handle. Restricted hosts can deny nested jobs."""
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        return None
    handle = wintypes.HANDLE(job)
    # CPython Popen owns this handle. Never reopen an exited process by numeric PID.
    process = getattr(proc, "_handle", None)
    if process is not None and kernel.AssignProcessToJobObject(handle, wintypes.HANDLE(int(process))):
        return handle
    kernel.CloseHandle(handle)
    return None


def close(job):
    if job is not None:
        ctypes.WinDLL("kernel32").CloseHandle(job)


def _terminate(job):
    kernel = ctypes.WinDLL("kernel32")
    if not kernel.TerminateJobObject(job, 124):
        return False
    info = _Accounting()
    deadline = time.monotonic() + 2
    while kernel.QueryInformationJobObject(job, 1, ctypes.byref(info), ctypes.sizeof(info), None):
        if info.active == 0:
            return True
        if time.monotonic() >= deadline:
            break
        time.sleep(0.02)
    return False


def _taskkill(pid):
    # Avoid searching the checkout for an executable. Discard diagnostics and avoid
    # waiting on inherited output pipes if the helper itself exceeds its deadline.
    path = ctypes.create_unicode_buffer(32768)
    length = ctypes.WinDLL("kernel32").GetSystemDirectoryW(path, len(path))
    if 0 < length < len(path):
        subprocess.run([os.path.join(path.value, "taskkill.exe"), "/T", "/F", "/PID", str(pid)],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=True, timeout=3)


def stop(proc, job):
    """Only a verified empty job confirms cleanup. A PID-based fallback is best effort."""
    if job is not None and _terminate(job):
        return True
    if proc.poll() is None:
        try:
            _taskkill(proc.pid)
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            proc.kill()
        except OSError:
            pass
    return False
