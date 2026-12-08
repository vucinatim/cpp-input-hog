"""
Gemini-backed planner implementation with strict schema validation.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from .config import GeminiSettings
from .gemini_client import GeminiClient, GeminiClientError
from .logging import append_jsonl
from .plan_parser import PlanValidationError, parse_plan_json
from .planner_base import Planner
from .rule_planner import RulePlanner
from .types import Observation, Plan


class _DetailedPlanValidationError(PlanValidationError):
    def __init__(self, message: str, response_dump: str = ""):
        super().__init__(message)
        self.response_dump = response_dump


class GeminiPlanner(Planner):
    def __init__(self, settings: GeminiSettings | None = None, client: GeminiClient | None = None):
        self._settings = settings or GeminiSettings.from_env()
        self._client = client or GeminiClient(self._settings)
        self._fallback = RulePlanner() if self._settings.fallback_to_rule else None
        self._log_path = Path(__file__).resolve().parent.parent / "logs" / "agent_llm_events.jsonl"

    @property
    def name(self) -> str:
        return f"gemini:{self._settings.model}"

    def plan(self, goal: str, observation: Observation) -> Plan:
        started = time.time()
        prompt = self._build_prompt(goal, observation)
        try:
            response = self._client.generate_plan_text(prompt)
            response_text = response.text
            plan, response_dump = self._parse_or_repair(
                goal=goal,
                observation=observation,
                response_text=response_text,
                primary_finish_reason=response.finish_reason,
                primary_usage=response.usage,
            )
            self._log_success(
                started=started,
                goal=goal,
                prompt=prompt,
                observation=observation,
                response_text=response_dump,
                finish_reason=response.finish_reason,
                usage=response.usage,
                plan=plan,
            )
            return plan
        except (GeminiClientError, PlanValidationError) as exc:
            response_dump = ""
            if isinstance(exc, _DetailedPlanValidationError):
                response_dump = exc.response_dump
            elif "response" in locals():
                response_dump = response.text
            self._log_failure(
                started=started,
                goal=goal,
                prompt=prompt,
                observation=observation,
                error_message=str(exc),
                response_text=response_dump,
                finish_reason=response.finish_reason if "response" in locals() else "",
                usage=response.usage if "response" in locals() else {},
            )
            if self._fallback is not None:
                plan = self._fallback.plan(goal, observation)
                plan.rationale = f"{plan.rationale} Fallback reason: Gemini failed ({exc}).".strip()
                return plan
            raise RuntimeError(f"Gemini planning failed: {exc}") from exc

    def _parse_or_repair(
        self,
        goal: str,
        observation: Observation,
        response_text: str,
        primary_finish_reason: str = "",
        primary_usage: dict[str, Any] | None = None,
    ) -> tuple[Plan, str]:
        try:
            plan = parse_plan_json(
                raw_text=response_text,
                goal=goal,
                planner_name=self.name,
                max_actions=self._settings.max_actions,
                max_abs_move=self._settings.max_abs_move,
                max_wait_ms=self._settings.max_wait_ms,
                supported_actions=self._settings.supported_actions,
            )
            return plan, response_text
        except PlanValidationError as original_error:
            primary_excerpt = _truncate(response_text, 800)
            token_hint = ""
            if primary_finish_reason.upper() == "MAX_TOKENS":
                used = ""
                if isinstance(primary_usage, dict) and primary_usage:
                    used = (
                        f" usage={json.dumps(primary_usage, ensure_ascii=True)}."
                    )
                token_hint = (
                    " Primary response was cut off by MAX_TOKENS."
                    f" Increase AGENT_GEMINI_MAX_OUTPUT_TOKENS (current={self._settings.max_output_tokens}).{used}"
                )
            repair_prompt = self._build_repair_prompt(goal=goal, observation=observation, invalid_output=response_text)
            try:
                repair_max_tokens = max(self._settings.max_output_tokens * 2, 4096)
                repair_response = self._client.generate_plan_text(
                    repair_prompt, max_output_tokens_override=repair_max_tokens
                )
            except GeminiClientError as repair_request_error:
                raise _DetailedPlanValidationError(
                    (
                        "Primary response parse failed and repair request failed. "
                        f"Primary parse error: {original_error}. "
                        f"Repair request error: {repair_request_error}. "
                        f"Primary response excerpt: {primary_excerpt}."
                        f"{token_hint}"
                    ),
                    response_dump=f"primary:\n{primary_excerpt}",
                ) from repair_request_error

            repair_text = repair_response.text
            repair_excerpt = _truncate(repair_text, 800)
            try:
                plan = parse_plan_json(
                    raw_text=repair_text,
                    goal=goal,
                    planner_name=self.name,
                    max_actions=self._settings.max_actions,
                    max_abs_move=self._settings.max_abs_move,
                    max_wait_ms=self._settings.max_wait_ms,
                    supported_actions=self._settings.supported_actions,
                )
                return plan, (
                    f"primary_response:\n{primary_excerpt}\n\n"
                    f"repair_response:\n{repair_excerpt}\n"
                    "note: final plan parsed from repair_response"
                )
            except PlanValidationError as repair_error:
                raise _DetailedPlanValidationError(
                    (
                        "Primary and repaired responses both failed parsing. "
                        f"Primary parse error: {original_error}. "
                        f"Repair parse error: {repair_error}. "
                        f"Primary response excerpt: {primary_excerpt}. "
                        f"Repair response excerpt: {repair_excerpt}."
                        f"{token_hint}"
                    ),
                    response_dump=(
                        f"primary_response:\n{primary_excerpt}\n\n"
                        f"repair_response:\n{repair_excerpt}"
                    ),
                ) from repair_error

    def _build_prompt(self, goal: str, observation: Observation) -> str:
        obs_payload = {
            "timestamp": observation.timestamp,
            "frame_size": observation.frame_size,
            "backend_name": observation.backend_name,
            "backend_connected": observation.backend_connected,
            "backend_status": observation.backend_status,
            "notes": observation.notes,
        }
        schema_text = {
            "rationale": "brief string",
            "actions": [
                {"type": "move", "x": 20, "y": -10},
                {"type": "wait", "ms": 120},
                {"type": "click", "button": "left", "clicks": 1},
                {"type": "open_folder", "path": "~/Desktop"},
                {"type": "type", "text": "Terminal"},
                {"type": "hotkey", "keys": ["cmd", "space"]},
            ],
        }
        supported = ", ".join(self._settings.supported_actions)
        return (
            "You are an input-planning component.\n"
            "Return JSON only. No markdown fences. No extra text.\n"
            f"Allowed action types: {supported}\n"
            f"Hard limits: max_actions={self._settings.max_actions}, "
            f"max_abs_move={self._settings.max_abs_move}, max_wait_ms={self._settings.max_wait_ms}\n"
            "If unsure, generate a tiny safe move.\n"
            f"JSON schema example: {json.dumps(schema_text, ensure_ascii=True)}\n"
            f"Goal: {goal}\n"
            f"Observation: {json.dumps(obs_payload, ensure_ascii=True)}\n"
        )

    def _build_repair_prompt(self, goal: str, observation: Observation, invalid_output: str) -> str:
        obs_payload = {
            "frame_size": observation.frame_size,
            "backend_name": observation.backend_name,
            "backend_connected": observation.backend_connected,
        }
        supported = ", ".join(self._settings.supported_actions)
        return (
            "Reformat the following model output into strict JSON only.\n"
            "Return one JSON object with keys: rationale (string), actions (array).\n"
            "No markdown. No explanations.\n"
            f"Allowed action types: {supported}\n"
            f"Limits: max_actions={self._settings.max_actions}, max_abs_move={self._settings.max_abs_move}, "
            f"max_wait_ms={self._settings.max_wait_ms}\n"
            f"Goal: {goal}\n"
            f"Observation summary: {json.dumps(obs_payload, ensure_ascii=True)}\n"
            f"Input to reformat:\n{_truncate(invalid_output, self._settings.request_log_char_limit)}\n"
        )

    def _log_success(
        self,
        started: float,
        goal: str,
        prompt: str,
        observation: Observation,
        response_text: str,
        finish_reason: str,
        usage: dict[str, Any],
        plan: Plan,
    ) -> None:
        self._append_log(
            {
                "ts": started,
                "planner": self.name,
                "model": self._settings.model,
                "goal": goal,
                "ok": True,
                "prompt": _truncate(prompt, self._settings.request_log_char_limit),
                "observation": observation,
                "finish_reason": finish_reason,
                "usage": usage,
                "model_response_text": _truncate(response_text, self._settings.request_log_char_limit),
                "plan": plan,
            }
        )

    def _log_failure(
        self,
        started: float,
        goal: str,
        prompt: str,
        observation: Observation,
        error_message: str,
        response_text: str = "",
        finish_reason: str = "",
        usage: dict[str, Any] | None = None,
    ) -> None:
        if usage is None:
            usage = {}
        self._append_log(
            {
                "ts": started,
                "planner": self.name,
                "model": self._settings.model,
                "goal": goal,
                "ok": False,
                "prompt": _truncate(prompt, self._settings.request_log_char_limit),
                "observation": observation,
                "finish_reason": finish_reason,
                "usage": usage,
                "error": error_message,
                "model_response_text": _truncate(response_text, self._settings.request_log_char_limit),
            }
        )

    def _append_log(self, payload: dict[str, Any]) -> None:
        try:
            append_jsonl(self._log_path, _to_jsonable(payload))
        except Exception:
            # Logging must never break planning.
            pass


def _truncate(value: Any, limit: int) -> Any:
    if not isinstance(value, str):
        return value
    if len(value) <= limit:
        return value
    return value[:limit] + f"... [truncated {len(value) - limit} chars]"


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
