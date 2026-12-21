"""Bridge layer that reuses the root impact.py module without modifying it.

Adds:
- Safe deterministic unique function IDs
- In-memory analysis cache invalidated when Git HEAD, status, or file mtimes change
- Minimal context extraction for POST /api/explain (selected function + direct callers only)
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys
from threading import Lock
from typing import Any

from .config import PROJECT_ROOT
from .risk import assess_risk

# Make the root prototype module importable without moving or editing it.
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import impact  # noqa: E402  (imported after adding PROJECT_ROOT to sys.path)

MAX_FUNCTION_LINES = 120
MAX_CALLERS_SENT = 25

_CACHE_LOCK = Lock()
_ANALYSIS_CACHE: dict[tuple[str, str], tuple[str, dict[str, Any], dict[str, dict[str, Any]]]] = {}


def clear_analysis_cache() -> None:
    with _CACHE_LOCK:
        _ANALYSIS_CACHE.clear()


def make_function_id(file_path: str, name: str, kind: str, line: int = 0) -> str:
    raw = f"{file_path}::{name}::{kind}::{line}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def _read_lines_safe(path: Path) -> list[str]:
    if not path.is_file():
        return []
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return []


def _repo_fingerprint(repo_root: Path, base_ref: str) -> str:
    """Compute a fast fingerprint capturing HEAD, working-tree status, and touched file stats."""
    head = impact.git(repo_root, "rev-parse", "HEAD").strip()
    status = impact.git(repo_root, "status", "--porcelain=v1", "-uall")
    parts = [base_ref, head, status]
    for line in status.splitlines():
        if len(line) < 4:
            continue
        rel = line[3:]
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1]
        full = repo_root / rel
        if full.is_file():
            try:
                st = full.stat()
                parts.append(f"{rel}:{st.st_mtime_ns}:{st.st_size}")
            except OSError:
                parts.append(f"{rel}:missing")
    return hashlib.sha1("\n".join(parts).encode("utf-8", errors="replace")).hexdigest()


def _extract_function_snippet(
    repo_root: Path,
    base_ref: str,
    change: dict[str, Any],
) -> tuple[str, int, int, bool]:
    """Return (snippet, start_line, end_line, truncated) for one changed function."""
    node = change["node"]
    line_range = impact.span(node)
    start_line = line_range.start
    end_line = line_range.stop - 1

    if change["kind"] == "removed":
        try:
            source = impact.git(repo_root, "show", f"{base_ref}:{change['file']}")
            lines = source.splitlines()
        except RuntimeError:
            return "", start_line, end_line, False
    else:
        lines = _read_lines_safe(repo_root / change["file"])

    if not lines:
        return "", start_line, end_line, False

    sliced = lines[max(0, start_line - 1):min(len(lines), end_line)]
    truncated = False
    if len(sliced) > MAX_FUNCTION_LINES:
        sliced = sliced[:MAX_FUNCTION_LINES]
        truncated = True
    return "\n".join(sliced), start_line, end_line, truncated


def _extract_caller_snippets(
    repo_root: Path,
    non_test_callers: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    cache: dict[str, list[str]] = {}
    for caller in non_test_callers[:MAX_CALLERS_SENT]:
        rel = caller["file"]
        if rel not in cache:
            cache[rel] = _read_lines_safe(repo_root / rel)
        lines = cache[rel]
        line_no = caller["line"]
        snippet = lines[line_no - 1].strip() if 1 <= line_no <= len(lines) else ""
        result.append({
            "file": rel,
            "line": line_no,
            "in": caller["in"],
            "confidence": caller["confidence"],
            "snippet": snippet,
        })
    return result


def _serialize_change(change: dict[str, Any], used_ids: set[str]) -> dict[str, Any]:
    non_test_callers = [
        {
            "file": c["file"],
            "line": c["line"],
            "in": c["in"],
            "confidence": c["confidence"],
        }
        for c in change["callers"]
        if not impact.is_test(c["file"])
    ]
    test_callers = [
        {
            "file": c["file"],
            "line": c["line"],
            "in": c["in"],
            "confidence": c["confidence"],
        }
        for c in change["callers"]
        if impact.is_test(c["file"])
    ]
    routes = [{"method": m.upper(), "path": p} for m, p in change["routes"]]
    related_tests = list(change["tests"])
    risk = assess_risk(non_test_callers, routes, related_tests)
    line_range = impact.span(change["node"])

    base_id = make_function_id(change["file"], change["name"], change["kind"], line_range.start)
    fn_id = base_id
    counter = 2
    while fn_id in used_ids:
        fn_id = f"{base_id}-{counter}"
        counter += 1
    used_ids.add(fn_id)

    return {
        "id": fn_id,
        "name": change["name"],
        "file": change["file"],
        "kind": change["kind"],
        "start_line": line_range.start,
        "end_line": line_range.stop - 1,
        "is_test_file": impact.is_test(change["file"]),
        "routes": routes,
        "callers": non_test_callers,
        "test_callers": test_callers,
        "related_tests": related_tests,
        "risk": risk,
    }


def _resolve_repo_root(repo_path: Path) -> Path:
    return Path(impact.git(repo_path, "rev-parse", "--show-toplevel").strip())


def run_impact_analysis(
    repo_path: Path,
    base_ref: str = "HEAD",
    force_refresh: bool = False,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Run impact.analyse() with smart caching keyed on Git state + touched file stats."""
    repo_root = _resolve_repo_root(repo_path)
    cache_key = (str(repo_root), base_ref)
    fingerprint = _repo_fingerprint(repo_root, base_ref)

    if not force_refresh:
        with _CACHE_LOCK:
            cached = _ANALYSIS_CACHE.get(cache_key)
            if cached and cached[0] == fingerprint:
                payload = dict(cached[1])
                payload["cached"] = True
                return payload, cached[2]

    changes, warnings = impact.analyse(repo_root, base_ref)

    serialized: list[dict[str, Any]] = []
    raw_by_id: dict[str, dict[str, Any]] = {}
    used_ids: set[str] = set()
    for change in changes:
        item = _serialize_change(change, used_ids)
        serialized.append(item)
        raw_by_id[item["id"]] = change

    # Sort High -> Medium -> Low, then file and name for stable UI order.
    risk_order = {"High": 0, "Medium": 1, "Low": 2}
    serialized.sort(key=lambda c: (risk_order.get(c["risk"]["level"], 9), c["file"], c["name"], c["start_line"]))

    summary = {
        "total": len(serialized),
        "added": sum(1 for c in serialized if c["kind"] == "added"),
        "modified": sum(1 for c in serialized if c["kind"] == "modified"),
        "removed": sum(1 for c in serialized if c["kind"] == "removed"),
        "risk_high": sum(1 for c in serialized if c["risk"]["level"] == "High"),
        "risk_medium": sum(1 for c in serialized if c["risk"]["level"] == "Medium"),
        "risk_low": sum(1 for c in serialized if c["risk"]["level"] == "Low"),
        "warnings": len(warnings),
    }

    payload: dict[str, Any] = {
        "prototype": True,
        "cached": False,
        "repo_name": repo_root.name,
        "base": base_ref,
        "summary": summary,
        "functions": serialized,
        "warnings": warnings,
        "limits": [
            "Python only; frontend TypeScript/JavaScript is not analysed.",
            "Callers are matched by name: dynamic calls, aliases, and callbacks can be missed, and same-named functions can be wrongly flagged.",
            "Only direct callers are listed.",
            "'Related tests' means a test file calls the function or its URL; it is not code coverage.",
            "Comment-only edits inside a function still mark that function as modified.",
            "Module-level changes (constants, class fields) are not reported.",
            "Prototype only, not production software.",
        ],
    }

    with _CACHE_LOCK:
        _ANALYSIS_CACHE[cache_key] = (fingerprint, payload, raw_by_id)

    return dict(payload), raw_by_id


def build_explain_context(
    repo_path: Path,
    base_ref: str,
    function_id: str,
) -> dict[str, Any] | None:
    """Gather ONLY the selected function and its direct non-test callers."""
    payload, raw_by_id = run_impact_analysis(repo_path, base_ref)
    if function_id not in raw_by_id:
        return None

    repo_root = _resolve_repo_root(repo_path)
    public_item = next(f for f in payload["functions"] if f["id"] == function_id)
    raw_change = raw_by_id[function_id]

    snippet, start_line, end_line, truncated = _extract_function_snippet(repo_root, base_ref, raw_change)
    caller_snippets = _extract_caller_snippets(repo_root, public_item["callers"])

    return {
        "function": public_item,
        "function_snippet": snippet,
        "snippet_start_line": start_line,
        "snippet_end_line": end_line,
        "snippet_truncated": truncated,
        "caller_snippets": caller_snippets,
        "callers_total": len(public_item["callers"]),
        "callers_sent": len(caller_snippets),
    }
