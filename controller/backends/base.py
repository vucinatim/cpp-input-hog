"""
Backend interface for platform-specific input adapters.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

BackendStatus = Dict[str, Any]


class InputBackend(ABC):
    @property
    @abstractmethod
    def backend_name(self) -> str:
        """Human-readable backend name."""

    @abstractmethod
    def open(self) -> bool:
        """Initialize or connect backend resources."""

    @abstractmethod
    def close(self) -> None:
        """Release backend resources."""

    @abstractmethod
    def is_open(self) -> bool:
        """Whether backend is currently usable/open."""

    @abstractmethod
    def move_mouse(self, x: int, y: int) -> bool:
        """Inject relative mouse movement."""

    @abstractmethod
    def click_mouse(self, button: str = "left", clicks: int = 1) -> bool:
        """Inject mouse button clicks at current pointer location."""

    @abstractmethod
    def type_text(self, text: str) -> bool:
        """Inject typed text at current keyboard focus."""

    @abstractmethod
    def press_hotkey(self, keys: List[str]) -> bool:
        """Inject one hotkey combo (e.g. ['cmd', 'space'])."""

    @abstractmethod
    def get_last_error(self) -> int:
        """Last backend-specific error code."""

    @abstractmethod
    def format_error(self, code: Optional[int] = None) -> str:
        """Format backend-specific error codes into readable text."""

    @abstractmethod
    def get_status(self) -> Optional[BackendStatus]:
        """Return backend status details when available."""

    @abstractmethod
    def get_help_lines(self) -> List[str]:
        """Platform-specific setup/help hints."""
