"""
Perception utilities for agent loop.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

try:
    import mss
except ModuleNotFoundError:
    mss = None

from .types import Observation

try:
    from backends.base import InputBackend
except ModuleNotFoundError:
    from controller.backends.base import InputBackend


@dataclass
class ScreenSample:
    size: Optional[tuple[int, int]]
    available: bool
    note: str = ""


class ScreenSensor:
    def capture_metadata(self) -> ScreenSample:
        if mss is None:
            return ScreenSample(size=None, available=False, note="mss not installed")

        try:
            with mss.mss() as sct:
                mon = sct.monitors[0]
                size = (int(mon["width"]), int(mon["height"]))
                return ScreenSample(size=size, available=True)
        except Exception as exc:
            return ScreenSample(size=None, available=False, note=f"capture failed: {exc}")


class ObservationBuilder:
    def __init__(self, backend: InputBackend, screen_sensor: Optional[ScreenSensor] = None):
        self._backend = backend
        self._screen = screen_sensor or ScreenSensor()

    def sense(self) -> Observation:
        sample = self._screen.capture_metadata()
        status = self._backend.get_status() or {}
        notes = []
        if not sample.available and sample.note:
            notes.append(sample.note)

        return Observation(
            timestamp=time.time(),
            frame_size=sample.size,
            backend_name=self._backend.backend_name,
            backend_connected=self._backend.is_open(),
            backend_status=status,
            notes=notes,
        )

