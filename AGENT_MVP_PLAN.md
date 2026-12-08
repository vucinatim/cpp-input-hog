# Agent MVP Design

## Objective

Build a minimal AI-control loop that produces useful results immediately while staying modular for future expansion.

## Design Principles

- Keep action execution deterministic and typed.
- Separate perception, planning, execution, and verification.
- Allow planner swapping without touching executor/backend code.
- Keep logs first-class for replay and debugging.

## Module Layout

- `controller/agent/types.py`
  - Action, Observation, Plan, and Result dataclasses.
- `controller/agent/sensors.py`
  - Screen metadata capture (`mss`) + backend status sensing.
- `controller/agent/planner_base.py`
  - Planner interface.
- `controller/agent/rule_planner.py`
  - Deterministic planner for MVP goal parsing.
- `controller/agent/llm_planner_stub.py`
  - Stub placeholder for later LLM planner.
- `controller/agent/executor.py`
  - Executes typed actions on current backend.
- `controller/agent/loop.py`
  - Orchestrates `sense -> plan -> execute -> verify`.
- `controller/agent/logging.py`
  - JSONL event logging.
- `controller/agent_cli.py`
  - One-step CLI runner for testing and experiments.

## Execution Flow

1. Build observation from screen metadata + backend state.
2. Planner creates typed plan from goal text.
3. Executor runs actions with rate limiting.
4. Verification checks action success.
5. Step is persisted as JSONL event.

## MVP Scope

- Supported actions:
  - `move`
  - `wait`
- Stubbed actions (explicitly unsupported for now):
  - `click`
  - `type`
  - `hotkey`

## Why This Is Extendable

- New planners can be introduced by implementing `Planner`.
- New action types can be added in `types.py` and handled in `executor.py`.
- New sensors (OCR, object detection, active window parser) can be composed into `ObservationBuilder`.
- Existing backend adapter system remains unchanged.

## Next Steps

1. Add a `SendInput` backend for simple Windows user-space execution path.
2. Add OCR sensor module and include UI anchors in observation.
3. Add optional LLM planner that emits action JSON validated against typed actions.
4. Add retries and recovery policy in verification stage.
5. Add an Agent panel in `controller/app.py` to trigger agent steps interactively.

