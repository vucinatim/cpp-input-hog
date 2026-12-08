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
ERROR_INVALID_PARAMETER = 1006

kCGHIDEventTap = 0
kCGEventLeftMouseDown = 1
kCGEventLeftMouseUp = 2
kCGEventRightMouseDown = 3
kCGEventRightMouseUp = 4
kCGEventMouseMoved = 5
kCGMouseButtonLeft = 0
kCGMouseButtonRight = 1
kCGEventFlagMaskShift = 1 << 17
kCGEventFlagMaskControl = 1 << 18
kCGEventFlagMaskAlternate = 1 << 19
kCGEventFlagMaskCommand = 1 << 20

KEYCODE_RETURN = 36
KEYCODE_TAB = 48
KEYCODE_SPACE = 49
KEYCODE_DELETE = 51
KEYCODE_ESCAPE = 53
KEYCODE_COMMAND = 55
KEYCODE_SHIFT = 56
KEYCODE_OPTION = 58
KEYCODE_CONTROL = 59
KEYCODE_RIGHT_SHIFT = 60
KEYCODE_RIGHT_OPTION = 61
KEYCODE_RIGHT_CONTROL = 62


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

        self._app_services.CGEventCreateKeyboardEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint16,
            ctypes.c_bool,
        ]
        self._app_services.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p

        self._app_services.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        self._app_services.CGEventSetFlags.restype = None

        self._app_services.CGEventKeyboardSetUnicodeString.argtypes = [
            ctypes.c_void_p,
            ctypes.c_long,
            ctypes.POINTER(ctypes.c_uint16),
        ]
        self._app_services.CGEventKeyboardSetUnicodeString.restype = None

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

    def click_mouse(self, button: str = "left", clicks: int = 1) -> bool:
        if not self._is_open:
            self._last_error = ERROR_BACKEND_NOT_OPEN
            return False
        if not self._check_trust():
            self._is_open = False
            return False

        button = (button or "left").strip().lower()
        if button == "left":
            down_type, up_type, mouse_button = kCGEventLeftMouseDown, kCGEventLeftMouseUp, kCGMouseButtonLeft
        elif button == "right":
            down_type, up_type, mouse_button = kCGEventRightMouseDown, kCGEventRightMouseUp, kCGMouseButtonRight
        else:
            self._last_error = ERROR_INVALID_PARAMETER
            return False

        clicks = max(1, int(clicks))
        current = self._current_position()
        if current is None:
            return False

        for _ in range(clicks):
            down_event = self._app_services.CGEventCreateMouseEvent(None, down_type, current, mouse_button)
            up_event = self._app_services.CGEventCreateMouseEvent(None, up_type, current, mouse_button)
            if not down_event or not up_event:
                if down_event:
                    self._core_foundation.CFRelease(down_event)
                if up_event:
                    self._core_foundation.CFRelease(up_event)
                self._last_error = ERROR_EVENT_CREATE_FAILED
                return False

            try:
                self._app_services.CGEventPost(kCGHIDEventTap, down_event)
                self._app_services.CGEventPost(kCGHIDEventTap, up_event)
            finally:
                self._core_foundation.CFRelease(down_event)
                self._core_foundation.CFRelease(up_event)

        self._last_error = 0
        return True

    def type_text(self, text: str) -> bool:
        if not self._is_open:
            self._last_error = ERROR_BACKEND_NOT_OPEN
            return False
        if not self._check_trust():
            self._is_open = False
            return False
        if text is None:
            self._last_error = ERROR_INVALID_PARAMETER
            return False
        if text == "":
            self._last_error = 0
            return True

        for char in text:
            units = _to_utf16_units(char)
            if not units:
                continue
            arr = (ctypes.c_uint16 * len(units))(*units)
            down_event = self._app_services.CGEventCreateKeyboardEvent(None, 0, True)
            up_event = self._app_services.CGEventCreateKeyboardEvent(None, 0, False)
            if not down_event or not up_event:
                if down_event:
                    self._core_foundation.CFRelease(down_event)
                if up_event:
                    self._core_foundation.CFRelease(up_event)
                self._last_error = ERROR_EVENT_CREATE_FAILED
                return False
            try:
                self._app_services.CGEventKeyboardSetUnicodeString(down_event, len(units), arr)
                self._app_services.CGEventKeyboardSetUnicodeString(up_event, len(units), arr)
                self._app_services.CGEventPost(kCGHIDEventTap, down_event)
                self._app_services.CGEventPost(kCGHIDEventTap, up_event)
            finally:
                self._core_foundation.CFRelease(down_event)
                self._core_foundation.CFRelease(up_event)

        self._last_error = 0
        return True

    def press_hotkey(self, keys: list[str]) -> bool:
        if not self._is_open:
            self._last_error = ERROR_BACKEND_NOT_OPEN
            return False
        if not self._check_trust():
            self._is_open = False
            return False
        if not keys:
            self._last_error = ERROR_INVALID_PARAMETER
            return False

        modifier_codes = []
        modifier_flags = 0
        normal_codes = []
        for raw in keys:
            mapped = _map_hotkey_name(raw)
            if mapped is None:
                self._last_error = ERROR_INVALID_PARAMETER
                return False
            keycode, flag = mapped
            if flag:
                modifier_codes.append((keycode, flag))
                modifier_flags |= flag
            else:
                normal_codes.append(keycode)

        if not normal_codes:
            self._last_error = ERROR_INVALID_PARAMETER
            return False

        pressed_mods = []
        try:
            for mod_code, mod_flag in modifier_codes:
                event = self._app_services.CGEventCreateKeyboardEvent(None, mod_code, True)
                if not event:
                    self._last_error = ERROR_EVENT_CREATE_FAILED
                    return False
                self._app_services.CGEventSetFlags(event, modifier_flags)
                self._app_services.CGEventPost(kCGHIDEventTap, event)
                self._core_foundation.CFRelease(event)
                pressed_mods.append((mod_code, mod_flag))

            for code in normal_codes:
                down = self._app_services.CGEventCreateKeyboardEvent(None, code, True)
                up = self._app_services.CGEventCreateKeyboardEvent(None, code, False)
                if not down or not up:
                    if down:
                        self._core_foundation.CFRelease(down)
                    if up:
                        self._core_foundation.CFRelease(up)
                    self._last_error = ERROR_EVENT_CREATE_FAILED
                    return False
                try:
                    self._app_services.CGEventSetFlags(down, modifier_flags)
                    self._app_services.CGEventSetFlags(up, modifier_flags)
                    self._app_services.CGEventPost(kCGHIDEventTap, down)
                    self._app_services.CGEventPost(kCGHIDEventTap, up)
                finally:
                    self._core_foundation.CFRelease(down)
                    self._core_foundation.CFRelease(up)
        finally:
            for mod_code, _ in reversed(pressed_mods):
                up_mod = self._app_services.CGEventCreateKeyboardEvent(None, mod_code, False)
                if up_mod:
                    self._app_services.CGEventPost(kCGHIDEventTap, up_mod)
                    self._core_foundation.CFRelease(up_mod)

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
        if code == ERROR_INVALID_PARAMETER:
            return "Invalid click parameters"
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
            "click_supported": True,
            "keyboard_supported": True,
        }

    def get_help_lines(self) -> list[str]:
        return [
            "1. Open System Settings -> Privacy & Security -> Accessibility.",
            "2. Allow this app (or your terminal) to control your computer.",
            "3. Reopen the app and click Refresh.",
        ]


def _map_hotkey_name(raw_key: str) -> tuple[int, int] | None:
    key = (raw_key or "").strip().lower()
    mapping = {
        "cmd": (KEYCODE_COMMAND, kCGEventFlagMaskCommand),
        "command": (KEYCODE_COMMAND, kCGEventFlagMaskCommand),
        "ctrl": (KEYCODE_CONTROL, kCGEventFlagMaskControl),
        "control": (KEYCODE_CONTROL, kCGEventFlagMaskControl),
        "shift": (KEYCODE_SHIFT, kCGEventFlagMaskShift),
        "option": (KEYCODE_OPTION, kCGEventFlagMaskAlternate),
        "alt": (KEYCODE_OPTION, kCGEventFlagMaskAlternate),
        "enter": (KEYCODE_RETURN, 0),
        "return": (KEYCODE_RETURN, 0),
        "space": (KEYCODE_SPACE, 0),
        "tab": (KEYCODE_TAB, 0),
        "esc": (KEYCODE_ESCAPE, 0),
        "escape": (KEYCODE_ESCAPE, 0),
        "backspace": (KEYCODE_DELETE, 0),
    }
    if key in mapping:
        return mapping[key]

    ansi = {
        "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
        "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19,
        "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28,
        "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "l": 37, "j": 38,
        "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46, ".": 47,
        "`": 50,
    }
    if key in ansi:
        return ansi[key], 0
    return None


def _to_utf16_units(text: str) -> list[int]:
    if not text:
        return []
    encoded = text.encode("utf-16-le")
    return [int.from_bytes(encoded[i : i + 2], "little") for i in range(0, len(encoded), 2)]
