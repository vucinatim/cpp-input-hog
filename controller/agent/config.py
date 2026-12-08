"""
Configuration for Gemini planner integration.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from .env_loader import load_env_once


def _env_int(name: str, default: int, minimum: int | None = None) -> int:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        parsed = int(value)
    except ValueError:
        return default
    if minimum is not None and parsed < minimum:
        return minimum
    return parsed


def _env_float(name: str, default: float, minimum: float | None = None) -> float:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        parsed = float(value)
    except ValueError:
        return default
    if minimum is not None and parsed < minimum:
        return minimum
    return parsed


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name, "").strip().lower()
    if not value:
        return default
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    return default


def _env_action_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    actions = []
    for token in value.split(","):
        normalized = token.strip().lower()
        if normalized:
            actions.append(normalized)
    return tuple(actions) if actions else default


@dataclass(frozen=True)
class GeminiSettings:
    api_key: str
    model: str
    base_url: str
    timeout_seconds: float
    temperature: float
    max_output_tokens: int
    max_actions: int
    max_abs_move: int
    max_wait_ms: int
    supported_actions: tuple[str, ...]
    fallback_to_rule: bool
    request_log_char_limit: int

    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)

    @staticmethod
    def from_env() -> "GeminiSettings":
        load_env_once()
        return GeminiSettings(
            api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            model=os.getenv("AGENT_GEMINI_MODEL", "gemini-3-flash-preview").strip() or "gemini-3-flash-preview",
            base_url=os.getenv("AGENT_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").strip()
            or "https://generativelanguage.googleapis.com/v1beta",
            timeout_seconds=_env_float("AGENT_GEMINI_TIMEOUT_SECONDS", 15.0, minimum=1.0),
            temperature=_env_float("AGENT_GEMINI_TEMPERATURE", 0.2, minimum=0.0),
            max_output_tokens=_env_int("AGENT_GEMINI_MAX_OUTPUT_TOKENS", 2048, minimum=64),
            max_actions=_env_int("AGENT_GEMINI_MAX_ACTIONS", 8, minimum=1),
            max_abs_move=_env_int("AGENT_GEMINI_MAX_ABS_MOVE", 200, minimum=1),
            max_wait_ms=_env_int("AGENT_GEMINI_MAX_WAIT_MS", 2000, minimum=1),
            supported_actions=_env_action_list(
                "AGENT_GEMINI_SUPPORTED_ACTIONS", ("move", "wait", "click", "open_folder", "hotkey", "type")
            ),
            fallback_to_rule=_env_bool("AGENT_GEMINI_FALLBACK_TO_RULE", False),
            request_log_char_limit=_env_int("AGENT_GEMINI_LOG_CHAR_LIMIT", 6000, minimum=500),
        )
