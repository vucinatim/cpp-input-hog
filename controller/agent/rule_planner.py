"""
Deterministic rule-based planner for MVP.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List

from .planner_base import Planner
from .types import ClickAction, MoveAction, Observation, OpenFolderAction, Plan, WaitAction


class RulePlanner(Planner):
    @property
    def name(self) -> str:
        return "rule-planner-v1"

    def plan(self, goal: str, observation: Observation) -> Plan:
        raw_goal = goal.strip()
        text = raw_goal.lower()
        actions = self._actions_from_goal(raw_goal, text)
        rationale = "Rule-based fallback plan."
        if "double click" in text and "move" in text:
            rationale = "Detected move + double-click command sequence."
        elif "open folder" in text and "move" in text:
            rationale = "Detected move + open-folder command sequence."
        elif "open folder" in text:
            rationale = "Detected open-folder command."
        elif "double click" in text:
            rationale = "Detected double-click command."
        elif "circle" in text:
            rationale = "Detected 'circle' intent and produced a minimal movement loop."
        elif "square" in text:
            rationale = "Detected 'square' intent and produced a minimal movement loop."
        elif "move" in text:
            rationale = "Detected explicit move command."
        else:
            rationale = "No known pattern detected; defaulted to a tiny sanity move."

        return Plan(
            goal=goal,
            planner_name=self.name,
            actions=actions,
            rationale=f"{rationale} Backend: {observation.backend_name}.",
        )

    def _actions_from_goal(self, raw_goal: str, text: str) -> List:
        move_then_open = re.search(
            r"move\s+(-?\d+)\s+(-?\d+)\s+then\s+open\s+folder\s+(.+)$",
            raw_goal,
            flags=re.IGNORECASE,
        )
        if move_then_open:
            x = int(move_then_open.group(1))
            y = int(move_then_open.group(2))
            folder_path = self._extract_path(move_then_open.group(3))
            return [MoveAction(x=x, y=y), WaitAction(ms=120), OpenFolderAction(path=folder_path)]

        move_then_double_click = re.search(
            r"move\s+(-?\d+)\s+(-?\d+)\s+then\s+double\s+click$",
            raw_goal,
            flags=re.IGNORECASE,
        )
        if move_then_double_click:
            x = int(move_then_double_click.group(1))
            y = int(move_then_double_click.group(2))
            return [MoveAction(x=x, y=y), WaitAction(ms=100), ClickAction(button="left", clicks=2)]

        open_folder = re.search(r"open\s+folder\s+(.+)$", raw_goal, flags=re.IGNORECASE)
        if open_folder:
            folder_path = self._extract_path(open_folder.group(1))
            return [OpenFolderAction(path=folder_path)]

        if "double click" in text:
            return [ClickAction(button="left", clicks=2)]

        direct_move = re.search(r"move\s+(-?\d+)\s+(-?\d+)", text)
        if direct_move:
            x = int(direct_move.group(1))
            y = int(direct_move.group(2))
            return [MoveAction(x=x, y=y)]

        if "square" in text:
            size = self._extract_int(text, default=50)
            return [
                MoveAction(x=size, y=0),
                MoveAction(x=0, y=size),
                MoveAction(x=-size, y=0),
                MoveAction(x=0, y=-size),
            ]

        if "circle" in text:
            size = self._extract_int(text, default=30)
            return [
                MoveAction(x=size, y=0),
                MoveAction(x=0, y=size),
                MoveAction(x=-size, y=0),
                MoveAction(x=0, y=-size),
                WaitAction(ms=100),
            ]

        if "left" in text:
            return [MoveAction(x=-50, y=0)]
        if "right" in text:
            return [MoveAction(x=50, y=0)]
        if "up" in text:
            return [MoveAction(x=0, y=-50)]
        if "down" in text:
            return [MoveAction(x=0, y=50)]

        return [MoveAction(x=10, y=0), MoveAction(x=-10, y=0)]

    @staticmethod
    def _extract_int(text: str, default: int) -> int:
        match = re.search(r"(-?\d+)", text)
        if not match:
            return default
        try:
            return int(match.group(1))
        except ValueError:
            return default

    @staticmethod
    def _extract_path(raw_value: str) -> str:
        value = raw_value.strip()
        if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
            value = value[1:-1].strip()
        if not value:
            return "."
        return str(Path(value).expanduser())
