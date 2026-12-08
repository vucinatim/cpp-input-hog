"""
Minimal Gemini HTTP client for planner integration.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from .config import GeminiSettings


class GeminiClientError(RuntimeError):
    pass


@dataclass
class GeminiClientResponse:
    text: str
    raw: dict
    finish_reason: str
    usage: dict


class GeminiClient:
    def __init__(self, settings: GeminiSettings):
        self._settings = settings

    def generate_plan_text(self, prompt: str, max_output_tokens_override: int | None = None) -> GeminiClientResponse:
        if not self._settings.api_key:
            raise GeminiClientError("GEMINI_API_KEY is not set.")

        model_path = self._settings.model
        if not model_path.startswith("models/"):
            model_path = f"models/{model_path}"

        endpoint = (
            f"{self._settings.base_url.rstrip('/')}/{model_path}:generateContent"
            f"?key={self._settings.api_key}"
        )
        max_output_tokens = self._settings.max_output_tokens
        if max_output_tokens_override is not None:
            max_output_tokens = max(64, int(max_output_tokens_override))

        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": {
                "temperature": self._settings.temperature,
                "maxOutputTokens": max_output_tokens,
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self._settings.timeout_seconds) as resp:
                raw_body = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise GeminiClientError(f"Gemini HTTP {exc.code}: {body[:500]}") from exc
        except urllib.error.URLError as exc:
            raise GeminiClientError(f"Gemini network error: {exc.reason}") from exc
        except TimeoutError as exc:
            raise GeminiClientError("Gemini request timed out.") from exc

        try:
            data = json.loads(raw_body)
        except json.JSONDecodeError as exc:
            raise GeminiClientError(f"Gemini returned non-JSON response: {raw_body[:500]}") from exc

        text = _extract_text(data)
        finish_reason = _extract_finish_reason(data)
        usage = data.get("usageMetadata", {}) if isinstance(data.get("usageMetadata"), dict) else {}
        if not text:
            raise GeminiClientError(
                f"Gemini response had no text candidate (finishReason={finish_reason or 'unknown'}): {json.dumps(data)[:500]}"
            )
        return GeminiClientResponse(text=text, raw=data, finish_reason=finish_reason, usage=usage)


def _extract_text(data: dict) -> str:
    candidates = data.get("candidates")
    if not isinstance(candidates, list):
        return ""
    for candidate in candidates:
        content = candidate.get("content") if isinstance(candidate, dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list):
            continue
        parts_out: list[str] = []
        for part in parts:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                parts_out.append(part["text"])
        text = "\n".join(p for p in parts_out if p).strip()
        if text:
            return text
    return ""


def _extract_finish_reason(data: dict) -> str:
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return ""
    candidate0 = candidates[0]
    if not isinstance(candidate0, dict):
        return ""
    reason = candidate0.get("finishReason")
    return str(reason) if isinstance(reason, str) else ""
