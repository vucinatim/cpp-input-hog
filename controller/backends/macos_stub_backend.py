"""
macOS backend stub.
Real implementation can use Quartz CGEvent posting in a future phase.
"""

from __future__ import annotations

from typing import Optional

from .base import BackendStatus, InputBackend

ERROR_NOT_IMPLEMENTED = 1001


class MacOSStubBackend(InputBackend):
    def __init__(self):
        self._is_open = False
        self._last_error = ERROR_NOT_IMPLEMENTED

    @property
    def backend_name(self) -> str:
        return "macOS Adapter (Stub)"

    def open(self) -> bool:
        self._is_open = False
        self._last_error = ERROR_NOT_IMPLEMENTED
        return False

    def close(self) -> None:
        self._is_open = False
        self._last_error = 0

    def is_open(self) -> bool:
        return self._is_open

    def move_mouse(self, x: int, y: int) -> bool:
        _ = (x, y)
        self._last_error = ERROR_NOT_IMPLEMENTED
        return False

    def click_mouse(self, button: str = "left", clicks: int = 1) -> bool:
        _ = (button, clicks)
        self._last_error = ERROR_NOT_IMPLEMENTED
        return False

    def type_text(self, text: str) -> bool:
        _ = text
        self._last_error = ERROR_NOT_IMPLEMENTED
        return False

    def press_hotkey(self, keys: list[str]) -> bool:
        _ = keys
        self._last_error = ERROR_NOT_IMPLEMENTED
        return False

    def get_last_error(self) -> int:
        return self._last_error

    def format_error(self, code: Optional[int] = None) -> str:
        code = self._last_error if code is None else code
        if code == 0:
            return "OK"
        if code == ERROR_NOT_IMPLEMENTED:
            return "macOS backend is stubbed (not implemented yet)"
        return f"Backend error {code}"

    def get_status(self) -> Optional[BackendStatus]:
        return {
            "backend": "macos_stub",
            "implemented": False,
            "click_supported": False,
            "keyboard_supported": False,
            "message": "Adapter scaffold only. Quartz event injection not implemented yet.",
        }

    def get_help_lines(self) -> list[str]:
        return [
            "macOS adapter is currently a stub.",
            "Next step: implement Quartz-based mouse injection.",
            "Then grant Accessibility permission to the built app in System Settings.",
        ]
