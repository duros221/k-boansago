"""Gemini generateContent 호출. 무료 티어만 사용하고 검색 도구는 넣지 않습니다."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Optional

from pipeline.config import fallback_model_name, model_name

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiError(Exception):
    pass


class MissingKey(GeminiError):
    pass


def redact(text: str, key: str) -> str:
    if key:
        return text.replace(key, "[redacted]")
    return text


def _api_key() -> str:
    return (os.environ.get("GEMINI_API_KEY") or "").strip()


def generate_json(
    prompt: str,
    *,
    mock_response: Optional[dict] = None,
    sleeper: Callable[[float], None] = time.sleep,
    max_attempts: int = 3,
) -> tuple[dict, dict]:
    """JSON 객체와 호출 메타데이터를 반환합니다. 실행당 요청 수를 최소화합니다."""
    if mock_response is not None:
        return mock_response, {
            "model": "mock",
            "requests": 0,
            "mocked": True,
        }

    key = _api_key()
    if not key:
        raise MissingKey(
            "저장소 시크릿 GEMINI_API_KEY 가 없습니다. "
            "GitHub 저장소 Settings → Secrets and variables → Actions 에서 "
            "GEMINI_API_KEY 를 추가한 뒤 다시 실행하세요. "
            "키가 없어 이번 실행은 데이터를 바꾸지 않고 종료합니다."
        )

    models = [model_name()]
    fallback = fallback_model_name()
    if fallback and fallback not in models:
        models.append(fallback)

    last_error = "Gemini 호출에 실패했습니다."
    requests_made = 0
    for model in models:
        for attempt in range(1, max_attempts + 1):
            requests_made += 1
            try:
                payload = _post(model, prompt, key)
                parsed = _parse_json_payload(payload)
                return parsed, {
                    "model": model,
                    "requests": requests_made,
                    "mocked": False,
                    "attempt": attempt,
                }
            except urllib.error.HTTPError as exc:
                body = ""
                try:
                    body = exc.read().decode("utf-8", "replace")
                except Exception:  # noqa: BLE001
                    body = ""
                body = redact(body, key)
                last_error = f"HTTP {exc.code} ({model}): {body[:300]}"
                if exc.code == 429:
                    wait = min(20 * attempt, 60)
                    sleeper(wait)
                    continue
                if exc.code in {500, 503}:
                    sleeper(min(8 * attempt, 24))
                    continue
                break
            except GeminiError as exc:
                last_error = redact(str(exc), key)
                break
            except Exception as exc:  # noqa: BLE001
                last_error = redact(f"{type(exc).__name__}: {exc}", key)
                sleeper(min(5 * attempt, 15))
        # 다음 모델로 넘어가기 전에 짧게 쉽니다.
        sleeper(1)

    raise GeminiError(last_error)


def _post(model: str, prompt: str, key: str) -> dict:
    url = f"{API_ROOT}/{model}:generateContent"
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "maxOutputTokens": 8192,
        },
    }
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": key,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise GeminiError(redact(str(exc), key)) from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GeminiError("Gemini 응답이 JSON이 아닙니다.") from exc


def _parse_json_payload(payload: dict) -> dict:
    candidates = payload.get("candidates") or []
    if not candidates:
        feedback = payload.get("promptFeedback") or payload.get("prompt_feedback") or {}
        raise GeminiError(f"Gemini가 응답을 주지 않았습니다: {feedback}")
    parts = (((candidates[0] or {}).get("content") or {}).get("parts")) or []
    texts = [p.get("text") or "" for p in parts if isinstance(p, dict)]
    text = "\n".join(t for t in texts if t).strip()
    if not text:
        raise GeminiError("Gemini 응답 본문이 비어 있습니다.")
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GeminiError("Gemini JSON을 해석하지 못했습니다.") from exc
    if not isinstance(parsed, dict):
        raise GeminiError("Gemini JSON 최상위는 객체여야 합니다.")
    return parsed
