"""
Action execution layer for the agent loop.
"""

from __future__ import annotations

import os
import platform
import subprocess
import time
from pathlib import Path
from typing import List

from .types import (
    Action,
    ActionResult,
    ActionType,
    ClickAction,
    HotkeyAction,
    MoveAction,
    OpenFolderAction,
    TypeAction,
    WaitAction,
)

try:
    from backends.base import InputBackend
except ModuleNotFoundError:
    from controller.backends.base import InputBackend


class ActionExecutor:
    def __init__(self, backend: InputBackend, max_actions_per_second: float | None = None):
        self._backend = backend
        if max_actions_per_second is None:
            max_actions_per_second = get_configured_max_actions_per_second()
        self._max_actions_per_second = max(1.0, float(max_actions_per_second))

    @property
    def max_actions_per_second(self) -> float:
        return self._max_actions_per_second

    @property
    def cooldown_ms(self) -> int:
        return int(round(1000.0 / self._max_actions_per_second))

    def execute(self, actions: List[Action]) -> List[ActionResult]:
        results: List[ActionResult] = []
        min_interval = 1.0 / self._max_actions_per_second
        last_tick = 0.0

        for action in actions:
            now = time.time()
            if last_tick > 0.0:
                wait_for = min_interval - (now - last_tick)
                if wait_for > 0:
                    time.sleep(wait_for)
            last_tick = time.time()

            if isinstance(action, MoveAction):
                ok = self._backend.move_mouse(action.x, action.y)
                code = self._backend.get_last_error() if not ok else 0
                results.append(
                    ActionResult(
                        action_type=ActionType.MOVE,
                        success=ok,
                        error_code=code,
                        message="move ok" if ok else self._backend.format_error(code),
                        details={"x": action.x, "y": action.y},
                    )
                )
                continue

            if isinstance(action, WaitAction):
                time.sleep(max(0, action.ms) / 1000.0)
                results.append(
                    ActionResult(
                        action_type=ActionType.WAIT,
                        success=True,
                        message="wait ok",
                        details={"ms": action.ms},
                    )
                )
                continue

            if isinstance(action, ClickAction):
                ok = self._backend.click_mouse(action.button, action.clicks)
                code = self._backend.get_last_error() if not ok else 0
                results.append(
                    ActionResult(
                        action_type=ActionType.CLICK,
                        success=ok,
                        error_code=code,
                        message="click ok" if ok else self._backend.format_error(code),
                        details={"button": action.button, "clicks": action.clicks},
                    )
                )
                continue

            if isinstance(action, TypeAction):
                ok = self._backend.type_text(action.text)
                code = self._backend.get_last_error() if not ok else 0
                results.append(
                    ActionResult(
                        action_type=ActionType.TYPE,
                        success=ok,
                        error_code=code,
                        message="type ok" if ok else self._backend.format_error(code),
                        details={"text": action.text},
                    )
                )
                continue

            if isinstance(action, HotkeyAction):
                ok = self._backend.press_hotkey(action.keys)
                code = self._backend.get_last_error() if not ok else 0
                results.append(
                    ActionResult(
                        action_type=ActionType.HOTKEY,
                        success=ok,
                        error_code=code,
                        message="hotkey ok" if ok else self._backend.format_error(code),
                        details={"keys": action.keys},
                    )
                )
                continue

            if isinstance(action, OpenFolderAction):
                ok, message = _open_folder(action.path)
                results.append(
                    ActionResult(
                        action_type=ActionType.OPEN_FOLDER,
                        success=ok,
                        message=message,
                        error_code=0 if ok else 1,
                        details={"path": action.path},
                    )
                )
                continue

            results.append(self._unsupported(ActionType.WAIT, "unknown action type", {"repr": repr(action)}))

        return results

    @staticmethod
    def _unsupported(action_type: ActionType, message: str, details: dict) -> ActionResult:
        return ActionResult(
            action_type=action_type,
            success=False,
            message=message,
            error_code=1,
            details=details,
        )


def get_configured_max_actions_per_second(default: float = 20.0) -> float:
    raw = os.getenv("AGENT_MAX_ACTIONS_PER_SECOND", "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return max(1.0, value)


def _open_folder(path_text: str) -> tuple[bool, str]:
    path = Path(path_text).expanduser()
    if not path.exists():
        return False, f"Folder does not exist: {path}"
    if not path.is_dir():
        return False, f"Path is not a folder: {path}"

    system = platform.system()
    try:
        if system == "Windows":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.run(["open", str(path)], check=True)
        else:
            subprocess.run(["xdg-open", str(path)], check=True)
    except Exception as exc:
        return False, f"Failed to open folder: {exc}"
    return True, f"Opened folder: {path}"
