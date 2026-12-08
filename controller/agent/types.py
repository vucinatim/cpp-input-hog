"""
Typed models for the agent MVP loop.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Union


class ActionType(str, Enum):
    MOVE = "move"
    CLICK = "click"
    TYPE = "type"
    HOTKEY = "hotkey"
    WAIT = "wait"
    OPEN_FOLDER = "open_folder"


@dataclass
class MoveAction:
    x: int
    y: int
    type: ActionType = ActionType.MOVE


@dataclass
class ClickAction:
    button: str = "left"
    clicks: int = 1
    type: ActionType = ActionType.CLICK


@dataclass
class TypeAction:
    text: str = ""
    type: ActionType = ActionType.TYPE


@dataclass
class HotkeyAction:
    keys: List[str] = field(default_factory=list)
    type: ActionType = ActionType.HOTKEY


@dataclass
class WaitAction:
    ms: int = 200
    type: ActionType = ActionType.WAIT


@dataclass
class OpenFolderAction:
    path: str
    type: ActionType = ActionType.OPEN_FOLDER


Action = Union[MoveAction, ClickAction, TypeAction, HotkeyAction, WaitAction, OpenFolderAction]


@dataclass
class Observation:
    timestamp: float
    frame_size: Optional[tuple[int, int]]
    backend_name: str
    backend_connected: bool
    backend_status: Dict[str, Any]
    notes: List[str] = field(default_factory=list)


@dataclass
class Plan:
    goal: str
    planner_name: str
    actions: List[Action]
    rationale: str = ""


@dataclass
class ActionResult:
    action_type: ActionType
    success: bool
    message: str
    error_code: int = 0
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class StepResult:
    observation: Observation
    plan: Plan
    action_results: List[ActionResult]
    ok: bool
    verify_message: str
    log_file: str
    max_actions_per_second: float = 0.0
    cooldown_ms: int = 0
