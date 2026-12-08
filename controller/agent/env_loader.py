"""
Lightweight .env loader for local development and packaged runs.
"""

from __future__ import annotations

import os
import re
import sys
import threading
from pathlib import Path

_LOCK = threading.Lock()
_LOADED = False
_LOADED_FILES: tuple[Path, ...] = ()


def load_env_once(override: bool = False) -> tuple[Path, ...]:
    global _LOADED, _LOADED_FILES
    with _LOCK:
        if _LOADED:
            return _LOADED_FILES

        loaded = []
        for env_path in _candidate_env_files():
            if env_path.exists() and env_path.is_file():
                _load_env_file(env_path, override=override)
                loaded.append(env_path)

        _LOADED_FILES = tuple(loaded)
        _LOADED = True
        return _LOADED_FILES


def _candidate_env_files() -> list[Path]:
    paths: list[Path] = []
    seen: set[Path] = set()

    controller_dir = Path(__file__).resolve().parent.parent
    repo_root = controller_dir.parent
    cwd = Path.cwd()

    for base in (cwd, controller_dir, repo_root):
        _append_unique(paths, seen, base / ".env")

    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        _append_unique(paths, seen, exe_dir / ".env")

    return paths


def _append_unique(paths: list[Path], seen: set[Path], path: Path) -> None:
    norm = path.resolve()
    if norm in seen:
        return
    seen.add(norm)
    paths.append(norm)


def _load_env_file(path: Path, override: bool = False) -> None:
    assignments: dict[str, str] = {}

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue

        parsed = _parse_value(value.strip())
        assignments[key] = parsed

    for key, parsed in assignments.items():
        if override or key not in os.environ:
            os.environ[key] = parsed


def _parse_value(value: str) -> str:
    if not value:
        return ""

    if value[0] in {"'", '"'}:
        quote = value[0]
        end = _find_closing_quote(value, quote)
        if end > 0:
            body = value[1:end]
        else:
            body = value[1:]
        if quote == '"':
            return bytes(body, "utf-8").decode("unicode_escape")
        return body

    # For unquoted values, trim inline comments starting with whitespace + #.
    value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
    return value


def _find_closing_quote(value: str, quote: str) -> int:
    idx = 1
    while idx < len(value):
        ch = value[idx]
        if ch == quote and value[idx - 1] != "\\":
            return idx
        idx += 1
    return -1
