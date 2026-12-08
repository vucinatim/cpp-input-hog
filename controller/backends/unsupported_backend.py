"""
Fallback backend for unsupported platforms.
"""

from __future__ import annotations

from typing import Optional

from .base import BackendStatus, InputBackend

ERROR_UNSUPPORTED_PLATFORM = 2001


class UnsupportedBackend(InputBackend):
    def __init__(self, platform_name: str):
        self._platform_name = platform_name
        self._last_error = ERROR_UNSUPPORTED_PLATFORM

    @property
    def backend_name(self) -> str:
        return f"Unsupported Platform ({self._platform_name})"

    def open(self) -> bool:
        self._last_error = ERROR_UNSUPPORTED_PLATFORM
        return False

    def close(self) -> None:
        self._last_error = 0

    def is_open(self) -> bool:
        return False

    def move_mouse(self, x: int, y: int) -> bool:
        _ = (x, y)
        self._last_error = ERROR_UNSUPPORTED_PLATFORM
        return False

    def click_mouse(self, button: str = "left", clicks: int = 1) -> bool:
        _ = (button, clicks)
        self._last_error = ERROR_UNSUPPORTED_PLATFORM
        return False

    def type_text(self, text: str) -> bool:
        _ = text
        self._last_error = ERROR_UNSUPPORTED_PLATFORM
        return False

    def press_hotkey(self, keys: list[str]) -> bool:
        _ = keys
        self._last_error = ERROR_UNSUPPORTED_PLATFORM
        return False

    def get_last_error(self) -> int:
        return self._last_error

    def format_error(self, code: Optional[int] = None) -> str:
        code = self._last_error if code is None else code
        if code == 0:
            return "OK"
        if code == ERROR_UNSUPPORTED_PLATFORM:
            return f"Platform '{self._platform_name}' is not supported yet"
        return f"Backend error {code}"

    def get_status(self) -> Optional[BackendStatus]:
        return {
            "backend": "unsupported",
            "platform": self._platform_name,
            "implemented": False,
            "click_supported": False,
            "keyboard_supported": False,
        }

    def get_help_lines(self) -> list[str]:
        return [
            f"Platform '{self._platform_name}' is not supported yet.",
            "Add a platform adapter under controller/backends/ to enable injection.",
        ]
