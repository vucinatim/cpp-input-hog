"""
macOS user-space backend using CoreGraphics event posting.
"""

from __future__ import annotations

import ctypes
from typing import Optional

from .base import BackendStatus, InputBackend

ERROR_NOT_TRUSTED = 1002
ERROR_COREGRAPHICS_UNAVAILABLE = 1003
ERROR_EVENT_CREATE_FAILED = 1004
ERROR_BACKEND_NOT_OPEN = 1005

kCGHIDEventTap = 0
kCGEventMouseMoved = 5
kCGMouseButtonLeft = 0


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class MacOSBackend(InputBackend):
    def __init__(self):
        self._last_error = 0
        self._is_open = False
        self._trusted = False
        self._available = False
        self._load_error = ""

        try:
            self._app_services = ctypes.CDLL(
                "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
            )
            self._core_foundation = ctypes.CDLL(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
            )
            self._configure_symbols()
            self._available = True
        except OSError as exc:
            self._available = False
            self._load_error = str(exc)
            self._last_error = ERROR_COREGRAPHICS_UNAVAILABLE

    def _configure_symbols(self) -> None:
        self._app_services.CGEventCreate.argtypes = [ctypes.c_void_p]
        self._app_services.CGEventCreate.restype = ctypes.c_void_p

        self._app_services.CGEventGetLocation.argtypes = [ctypes.c_void_p]
        self._app_services.CGEventGetLocation.restype = CGPoint

        self._app_services.CGEventCreateMouseEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            CGPoint,
            ctypes.c_uint32,
        ]
        self._app_services.CGEventCreateMouseEvent.restype = ctypes.c_void_p

        self._app_services.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        self._app_services.CGEventPost.restype = None

        self._app_services.AXIsProcessTrusted.argtypes = []
        self._app_services.AXIsProcessTrusted.restype = ctypes.c_bool

        self._core_foundation.CFRelease.argtypes = [ctypes.c_void_p]
        self._core_foundation.CFRelease.restype = None

    @property
    def backend_name(self) -> str:
        return "macOS Quartz Backend"

    def _check_trust(self) -> bool:
        if not self._available:
            self._trusted = False
            self._last_error = ERROR_COREGRAPHICS_UNAVAILABLE
            return False

        self._trusted = bool(self._app_services.AXIsProcessTrusted())
        if not self._trusted:
            self._last_error = ERROR_NOT_TRUSTED
            return False

        self._last_error = 0
        return True

    def open(self) -> bool:
        if not self._available:
            self._is_open = False
            self._last_error = ERROR_COREGRAPHICS_UNAVAILABLE
            return False

        self._is_open = self._check_trust()
        return self._is_open

    def close(self) -> None:
        self._is_open = False
        self._last_error = 0

    def is_open(self) -> bool:
        return self._is_open

    def _current_position(self) -> Optional[CGPoint]:
        event_ref = self._app_services.CGEventCreate(None)
        if not event_ref:
            self._last_error = ERROR_EVENT_CREATE_FAILED
            return None
        try:
            return self._app_services.CGEventGetLocation(event_ref)
        finally:
            self._core_foundation.CFRelease(event_ref)

    def move_mouse(self, x: int, y: int) -> bool:
        if not self._is_open:
            self._last_error = ERROR_BACKEND_NOT_OPEN
            return False
        if not self._check_trust():
            self._is_open = False
            return False

        current = self._current_position()
        if current is None:
            return False

        target = CGPoint(current.x + float(x), current.y + float(y))
        move_event = self._app_services.CGEventCreateMouseEvent(
            None,
            kCGEventMouseMoved,
            target,
            kCGMouseButtonLeft,
        )
        if not move_event:
            self._last_error = ERROR_EVENT_CREATE_FAILED
            return False

        try:
            self._app_services.CGEventPost(kCGHIDEventTap, move_event)
        finally:
            self._core_foundation.CFRelease(move_event)

        self._last_error = 0
        return True

    def get_last_error(self) -> int:
        return self._last_error

    def format_error(self, code: Optional[int] = None) -> str:
        code = self._last_error if code is None else code
        if code == 0:
            return "OK"
        if code == ERROR_NOT_TRUSTED:
            return "Accessibility permission missing (System Settings -> Privacy & Security -> Accessibility)"
        if code == ERROR_COREGRAPHICS_UNAVAILABLE:
            return f"CoreGraphics unavailable: {self._load_error or 'framework load failed'}"
        if code == ERROR_EVENT_CREATE_FAILED:
            return "Failed to create macOS event object"
        if code == ERROR_BACKEND_NOT_OPEN:
            return "Backend not open"
        return f"Backend error {code}"

    def get_status(self) -> Optional[BackendStatus]:
        if not self._available:
            return {
                "backend": "macos",
                "implemented": True,
                "available": False,
                "trusted": False,
                "message": self.format_error(ERROR_COREGRAPHICS_UNAVAILABLE),
            }

        trusted_now = bool(self._app_services.AXIsProcessTrusted())
        return {
            "backend": "macos",
            "implemented": True,
            "available": True,
            "open": self._is_open,
            "trusted": trusted_now,
        }

    def get_help_lines(self) -> list[str]:
        return [
            "1. Open System Settings -> Privacy & Security -> Accessibility.",
            "2. Allow this app (or your terminal) to control your computer.",
            "3. Reopen the app and click Refresh.",
        ]

