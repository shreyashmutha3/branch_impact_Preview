"""Optional OpenAI-compatible LLM client for POST /api/explain.

Uses Python standard library urllib only. Keeps LLM_API_KEY strictly on the
backend. Never alters deterministic risk labels from risk.py.
Caches identical explanation requests in memory to avoid slow repeat calls.
"""
from __future__ import annotations

import hashlib
import json
from threading import Lock
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .config import Settings

AI_LABEL = "AI suggestion, verify it"

_EXPLAIN_CACHE_LOCK = Lock()
_EXPLAIN_CACHE: dict[str, dict[str, Any]] = {}


class LLMError(RuntimeError):
    """Raised when the optional LLM provider fails or returns invalid data."""


def clear_explain_cache() -> None:
    with _EXPLAIN_CACHE_LOCK:
        _EXPLAIN_CACHE.clear()


def _validate_base_url(base_url: str) -> str:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise LLMError("LLM_BASE_URL must be a valid http:// or https:// URL.")
    return base_url.rstrip("/")


def _build_messages(context: dict[str, Any]) -> list[dict[str, str]]:
    fn = context["function"]
    test_count = len(fn["related_tests"])
    system = (
        "You are a careful code reviewer assisting a developer before pushing a Python branch. "
        "Explain the risk of the given changed function and suggest practical tests to run or write. "
        "Only rely on the code snippet, direct callers, and facts provided. "
        "If existing related tests are listed, DO NOT claim there are no tests. "
        "Never claim to change or override the deterministic risk label. "
        "Be concise, honest about unknowns, and respond in valid JSON with keys: "
        "\"explanation\" (string) and \"suggested_tests\" (array of short strings)."
    )

    caller_lines = [
        f"- {c['file']}:{c['line']} in {c['in']} ({c['confidence']}): {c['snippet']}"
        for c in context["caller_snippets"]
    ]
    callers_text = "\n".join(caller_lines) if caller_lines else "(none found)"

    route_lines = [f"- {r['method']} {r['path']}" for r in fn["routes"]]
    routes_text = "\n".join(route_lines) if route_lines else "(none detected)"

    tests_text = ", ".join(fn["related_tests"]) if fn["related_tests"] else "(none found)"
    truncated_note = " (truncated to first 120 lines)" if context["snippet_truncated"] else ""

    user = (
        f"Changed function: {fn['name']} ({fn['kind']}) in {fn['file']}"
        f" [lines {context['snippet_start_line']}-{context['snippet_end_line']}]{truncated_note}\n"
        f"Fixed deterministic risk label: {fn['risk']['level']} — {fn['risk']['reason']}\n"
        f"API routes ({len(fn['routes'])}):\n{routes_text}\n"
        f"Existing related test matches ({test_count}, match by call/URL, not coverage): {tests_text}\n\n"
        f"Function code:\n```python\n{context['function_snippet']}\n```\n\n"
        f"Direct non-test callers ({context['callers_sent']} of {context['callers_total']} sent):\n"
        f"{callers_text}"
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _parse_llm_content(raw_content: str) -> tuple[str, list[str]]:
    text = raw_content.strip()
    if text.startswith("```"):
        parts = text.split("\n", 1)
        text = parts[1] if len(parts) > 1 else text
        if text.endswith("```"):
            text = text[:-3].strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return raw_content.strip(), []

    if isinstance(parsed, dict):
        explanation = str(parsed.get("explanation", "")).strip() or raw_content.strip()
        raw_tests = parsed.get("suggested_tests", [])
        if isinstance(raw_tests, list):
            suggested_tests = [str(item).strip() for item in raw_tests[:12] if str(item).strip()]
        else:
            suggested_tests = []
        return explanation, suggested_tests
    return raw_content.strip(), []


def _cache_key(settings: Settings, context: dict[str, Any]) -> str:
    fn = context["function"]
    raw = json.dumps(
        {
            "base_url": settings.llm_base_url,
            "model": settings.llm_model,
            "id": fn["id"],
            "risk": fn["risk"],
            "snippet": context["function_snippet"],
            "callers": context["caller_snippets"],
            "tests": fn["related_tests"],
        },
        sort_keys=True,
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def call_openai_compatible(
    settings: Settings,
    context: dict[str, Any],
    force_refresh: bool = False,
) -> dict[str, Any]:
    if not settings.llm_configured:
        raise LLMError("LLM is not configured (set LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL in webapp/.env).")

    base_url = _validate_base_url(settings.llm_base_url)
    key = _cache_key(settings, context)

    if not force_refresh:
        with _EXPLAIN_CACHE_LOCK:
            cached = _EXPLAIN_CACHE.get(key)
            if cached is not None:
                hit = dict(cached)
                hit["cached"] = True
                return hit

    url = f"{base_url}/chat/completions"
    body = json.dumps({
        "model": settings.llm_model,
        "messages": _build_messages(context),
        "temperature": 0.2,
    }).encode("utf-8")

    request = urllib.request.Request(
        url=url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.llm_api_key}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=settings.llm_timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise LLMError(f"LLM provider returned HTTP {exc.code}: {detail or exc.reason}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMError(f"Could not reach LLM provider: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise LLMError("LLM provider returned invalid JSON.") from exc

    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("LLM provider response did not include choices[0].message.content.") from exc

    explanation, suggested_tests = _parse_llm_content(str(content))
    fn = context["function"]

    result = {
        "function_id": fn["id"],
        "function_name": fn["name"],
        "label": AI_LABEL,
        "model": settings.llm_model,
        "cached": False,
        "risk_level": fn["risk"]["level"],
        "risk_reason": fn["risk"]["reason"],
        "risk_label_unchanged": True,
        "explanation": explanation,
        "suggested_tests": suggested_tests,
        "sent_summary": {
            "function_file": fn["file"],
            "function_lines": f"{context['snippet_start_line']}-{context['snippet_end_line']}",
            "snippet_truncated": context["snippet_truncated"],
            "direct_callers_sent": context["callers_sent"],
            "direct_callers_total": context["callers_total"],
        },
    }

    with _EXPLAIN_CACHE_LOCK:
        _EXPLAIN_CACHE[key] = dict(result)

    return result
