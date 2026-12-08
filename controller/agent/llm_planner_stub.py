"""
LLM planner stub.

This keeps architecture extension-friendly while MVP uses RulePlanner.
"""

from __future__ import annotations

from .planner_base import Planner
from .types import Observation, Plan


class LLMPlannerStub(Planner):
    @property
    def name(self) -> str:
        return "llm-planner-stub"

    def plan(self, goal: str, observation: Observation) -> Plan:
        _ = observation
        raise NotImplementedError(
            "LLM planner is not implemented yet. Use RulePlanner for MVP."
        )

