"""
Windows kernel-driver backend (InputHog.sys) via DeviceIoControl.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Optional

from .base import BackendStatus, InputBackend

# Constants (must match shared/ioctl.h)
INPUT_HOG_DEVICE_TYPE = 0x8000
FILE_ANY_ACCESS = 0
METHOD_BUFFERED = 0


def _ctl_code(device_type: int, function: int, method: int, access: int) -> int:
    return (device_type << 16) | (access << 14) | (function << 2) | method


IOCTL_INPUT_HOG_MOVE_MOUSE = _ctl_code(
    INPUT_HOG_DEVICE_TYPE, 0x801, METHOD_BUFFERED, FILE_ANY_ACCESS
)
IOCTL_INPUT_HOG_GET_STATUS = _ctl_code(
    INPUT_HOG_DEVICE_TYPE, 0x802, METHOD_BUFFERED, FILE_ANY_ACCESS
)

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80


class MOUSE_MOVE_REQUEST(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("x", ctypes.c_long),
        ("y", ctypes.c_long),
    ]


class INPUT_HOG_STATUS(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("version", ctypes.c_ulong),
        ("injectionInitialized", ctypes.c_ulong),
        ("callbackFound", ctypes.c_ulong),
        ("lastInitStatus", ctypes.c_long),
        ("lastInjectStatus", ctypes.c_long),
        ("totalRequests", ctypes.c_ulong),
        ("failedRequests", ctypes.c_ulong),
    ]


ERROR_CODES = {
    2: "ERROR_FILE_NOT_FOUND (driver/device not found)",
    5: "ERROR_ACCESS_DENIED (run as Administrator)",
    6: "ERROR_INVALID_HANDLE",
    31: "ERROR_GEN_FAILURE (driver returned error)",
    87: "ERROR_INVALID_PARAMETER (wrong buffer/IOCTL)",
    1167: "ERROR_DEVICE_NOT_CONNECTED",
}


class WindowsInputBackend(InputBackend):
    def __init__(self, device_path: str = r"\\.\InputHog"):
        self._device_path = device_path
        self._handle = None
        self._last_error = 0

    @property
    def backend_name(self) -> str:
        return "Windows InputHog Driver"

    def open(self) -> bool:
        self._handle = ctypes.windll.kernel32.CreateFileW(
            self._device_path,
            GENERIC_READ | GENERIC_WRITE,
            FILE_SHARE_READ | FILE_SHARE_WRITE,
            None,
            OPEN_EXISTING,
            FILE_ATTRIBUTE_NORMAL,
            None,
        )
        ok = self._handle != wintypes.HANDLE(-1).value
        if not ok:
            self._handle = None
            self._last_error = ctypes.windll.kernel32.GetLastError()
        else:
            self._last_error = 0
        return ok

    def close(self) -> None:
        if self._handle is not None:
            ctypes.windll.kernel32.CloseHandle(self._handle)
            self._handle = None
        self._last_error = 0

    def is_open(self) -> bool:
        return self._handle is not None

    def move_mouse(self, x: int, y: int) -> bool:
        if self._handle is None:
            self._last_error = 6  # ERROR_INVALID_HANDLE
            return False

        req = MOUSE_MOVE_REQUEST(x=x, y=y)
        buffer = ctypes.create_string_buffer(ctypes.sizeof(req))
        ctypes.memmove(buffer, ctypes.byref(req), ctypes.sizeof(req))

        bytes_returned = wintypes.DWORD()
        ok = ctypes.windll.kernel32.DeviceIoControl(
            self._handle,
            IOCTL_INPUT_HOG_MOVE_MOUSE,
            buffer,
            ctypes.sizeof(req),
            None,
            0,
            ctypes.byref(bytes_returned),
            None,
        )
        if not ok:
            self._last_error = ctypes.windll.kernel32.GetLastError()
        else:
            self._last_error = 0
        return bool(ok)

    def get_last_error(self) -> int:
        return self._last_error

    def format_error(self, code: Optional[int] = None) -> str:
        code = self._last_error if code is None else code
        return ERROR_CODES.get(code, f"Win32 error {code}")

    def get_status(self) -> Optional[BackendStatus]:
        if self._handle is None:
            self._last_error = 6  # ERROR_INVALID_HANDLE
            return None

        out_status = INPUT_HOG_STATUS()
        bytes_returned = wintypes.DWORD()
        ok = ctypes.windll.kernel32.DeviceIoControl(
            self._handle,
            IOCTL_INPUT_HOG_GET_STATUS,
            None,
            0,
            ctypes.byref(out_status),
            ctypes.sizeof(out_status),
            ctypes.byref(bytes_returned),
            None,
        )
        if not ok:
            self._last_error = ctypes.windll.kernel32.GetLastError()
            return None

        self._last_error = 0
        return {
            "backend": "windows",
            "version": int(out_status.version),
            "injection_initialized": bool(out_status.injectionInitialized),
            "callback_found": bool(out_status.callbackFound),
            "last_init_status": int(out_status.lastInitStatus),
            "last_inject_status": int(out_status.lastInjectStatus),
            "total_requests": int(out_status.totalRequests),
            "failed_requests": int(out_status.failedRequests),
        }

    def get_help_lines(self) -> list[str]:
        return [
            "1. Enable test signing: bcdedit /set testsigning on (reboot)",
            "2. Install driver: sc create InputHog type= kernel binPath= \"path\\InputHog.sys\"",
            "3. Start driver: sc start InputHog",
            "4. Run this app as Administrator",
        ]
