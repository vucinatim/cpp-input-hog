"""
Agent orchestration loop (sense -> plan -> execute -> verify).
"""

from __future__ import annotations

import os
import time
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict

from .executor import ActionExecutor
from .logging import append_jsonl
from .planner_base import Planner
from .sensors import ObservationBuilder
from .types import StepResult

try:
    from backends.base import InputBackend
except ModuleNotFoundError:
    from controller.backends.base import InputBackend


def _to_jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return _to_jsonable(asdict(value))
    if isinstance(value, dict):
        return {str(k): _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(v) for v in value]
    return value


class AgentLoop:
    def __init__(
        self,
        backend: InputBackend,
        planner: Planner,
        log_file: str | None = None,
    ):
        self._backend = backend
        self._planner = planner
        self._observer = ObservationBuilder(backend)
        self._executor = ActionExecutor(backend)

        if log_file:
            self._log_file = Path(log_file)
        else:
            default_dir = Path(__file__).resolve().parent.parent
            self._log_file = default_dir / "logs" / "agent_events.jsonl"

    @property
    def log_file(self) -> str:
        return str(self._log_file)

    def run_step(self, goal: str) -> StepResult:
        started = time.time()

        observation = self._observer.sense()
        plan = self._planner.plan(goal=goal, observation=observation)
        action_results = self._executor.execute(plan.actions)

        ok = all(result.success for result in action_results)
        verify_message = "all actions succeeded" if ok else "one or more actions failed"

        step_result = StepResult(
            observation=observation,
            plan=plan,
            action_results=action_results,
            ok=ok,
            verify_message=verify_message,
            log_file=str(self._log_file),
            max_actions_per_second=self._executor.max_actions_per_second,
            cooldown_ms=self._executor.cooldown_ms,
        )

        payload: Dict[str, Any] = {
            "ts": started,
            "pid": os.getpid(),
            "goal": goal,
            "result": _to_jsonable(step_result),
        }
        append_jsonl(self._log_file, payload)
        return step_result
