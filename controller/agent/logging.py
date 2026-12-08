"""
JSONL logging helpers for agent loop traces.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def append_jsonl(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=True))
        fh.write("\n")

