"""
CLI entrypoint for agent MVP loop.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict, is_dataclass
from enum import Enum
from typing import Any

try:
    from agent.loop import AgentLoop
    from agent.env_loader import load_env_once
    from agent.llm_planner_stub import LLMPlannerStub
    from agent.gemini_planner import GeminiPlanner
    from agent.rule_planner import RulePlanner
    from backend_factory import create_backend
except ModuleNotFoundError:
    from controller.agent.loop import AgentLoop
    from controller.agent.env_loader import load_env_once
    from controller.agent.llm_planner_stub import LLMPlannerStub
    from controller.agent.gemini_planner import GeminiPlanner
    from controller.agent.rule_planner import RulePlanner
    from controller.backend_factory import create_backend


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return _jsonable(asdict(value))
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def _create_planner(name: str):
    selected = name.strip().lower()
    if selected == "gemini":
        return GeminiPlanner()
    if selected == "llm-stub":
        return LLMPlannerStub()
    return RulePlanner()


def main() -> int:
    load_env_once()
    parser = argparse.ArgumentParser(description="Run one MVP agent step.")
    parser.add_argument("--goal", required=True, help='Goal text, e.g. "move 30 0" or "square 40".')
    parser.add_argument(
        "--planner",
        choices=("rule", "gemini", "llm-stub"),
        default="rule",
        help="Planner implementation to use.",
    )
    parser.add_argument("--gemini-model", help="Optional Gemini model override for this run only.")
    parser.add_argument("--log-file", help="Optional path to JSONL log file.")
    args = parser.parse_args()

    if args.gemini_model:
        os.environ["AGENT_GEMINI_MODEL"] = args.gemini_model

    backend = create_backend()
    connected = backend.open()
    planner = _create_planner(args.planner)

    loop = AgentLoop(
        backend=backend,
        planner=planner,
        log_file=args.log_file,
    )

    try:
        step = loop.run_step(args.goal)
        payload = {
            "backend": backend.backend_name,
            "connected": connected,
            "planner": planner.name,
            "result": _jsonable(step),
        }
        print(json.dumps(payload, indent=2, ensure_ascii=True))
        return 0 if step.ok else 1
    except Exception as exc:
        payload = {
            "backend": backend.backend_name,
            "connected": connected,
            "planner": planner.name,
            "error": str(exc),
        }
        if "Gemini planning failed" in payload["error"]:
            payload["hint"] = "See controller/logs/agent_llm_events.jsonl for raw primary/repair responses."
        print(json.dumps(payload, indent=2, ensure_ascii=True), file=sys.stderr)
        return 2
    finally:
        backend.close()


if __name__ == "__main__":
    raise SystemExit(main())
