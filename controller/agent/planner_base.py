"""
Planner abstraction for agent loop.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from .types import Observation, Plan


class Planner(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Planner name for logs and diagnostics."""

    @abstractmethod
    def plan(self, goal: str, observation: Observation) -> Plan:
        """Create an executable action plan for a goal."""

