"""Repeatable speed benchmark for Branch Impact Preview.

Measures:
- impact.analyse() end-to-end and stage breakdown (find_changes, load_repo,
  find_callers, routes + route_tests)
- FastAPI GET /api/impact (cold + subsequent requests)

Does NOT modify the target repository.
"""
from __future__ import annotations

import json
from pathlib import Path
import statistics
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEBAPP_ROOT = PROJECT_ROOT / "webapp"
DEFAULT_REPO = (PROJECT_ROOT.parent / "full-stack-fastapi-template").resolve()
OUT_DIR = Path(__file__).resolve().parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(WEBAPP_ROOT) not in sys.path:
    sys.path.insert(0, str(WEBAPP_ROOT))

import impact  # noqa: E402


def ms(seconds: float) -> float:
    return round(seconds * 1000.0, 2)


def measure_analyse(repo: Path, base: str = "HEAD", runs: int = 5) -> dict:
    totals: list[float] = []
    breakdown = {
        "resolve_repo": [],
        "find_changes": [],
        "load_repo": [],
        "find_callers": [],
        "routes_and_tests": [],
    }
    py_file_count = 0
    changed_count = 0
    warning_count = 0

    for _ in range(runs):
        t0 = time.perf_counter()
        repo_root = Path(impact.git(repo, "rev-parse", "--show-toplevel").strip())
        resolved_base = base if base == "HEAD" else impact.git(repo_root, "merge-base", base, "HEAD").strip()
        t1 = time.perf_counter()

        warnings: list[str] = []
        changes = impact.find_changes(repo_root, resolved_base, warnings)
        t2 = time.perf_counter()

        trees = impact.load_repo(repo_root, warnings)
        t3 = time.perf_counter()

        caller_time = 0.0
        route_time = 0.0
        for change in changes:
            tc0 = time.perf_counter()
            change["callers"] = impact.find_callers(trees, change)
            tc1 = time.perf_counter()
            tr0 = time.perf_counter()
            change["routes"] = impact.routes(change["node"], trees.get(change["file"]))
            tests = [f"{c['file']}:{c['line']}" for c in change["callers"] if impact.is_test(c["file"])]
            for method, path in change["routes"]:
                tests += impact.route_tests(trees, method, path)
            change["tests"] = sorted(set(tests))
            tr1 = time.perf_counter()
            caller_time += tc1 - tc0
            route_time += tr1 - tr0
        t4 = time.perf_counter()

        py_file_count = len(trees)
        changed_count = len(changes)
        warning_count = len(dict.fromkeys(warnings))
        totals.append(t4 - t0)
        breakdown["resolve_repo"].append(t1 - t0)
        breakdown["find_changes"].append(t2 - t1)
        breakdown["load_repo"].append(t3 - t2)
        breakdown["find_callers"].append(caller_time)
        breakdown["routes_and_tests"].append(route_time)

    return {
        "runs": runs,
        "py_files_parsed": py_file_count,
        "changed_functions": changed_count,
        "warnings": warning_count,
        "total_ms": {
            "all": [ms(x) for x in totals],
            "cold": ms(totals[0]),
            "median": ms(statistics.median(totals)),
            "mean": ms(statistics.mean(totals)),
            "min": ms(min(totals)),
            "max": ms(max(totals)),
        },
        "breakdown_median_ms": {
            k: ms(statistics.median(v)) for k, v in breakdown.items()
        },
    }


def measure_api(repo: Path, base: str = "HEAD", runs: int = 5) -> dict:
    from fastapi.testclient import TestClient
    from backend.config import Settings
    from backend.main import create_app

    settings = Settings(
        repo_path=str(repo),
        base_ref=base,
        llm_base_url="https://api.openai.com/v1",
        llm_api_key="",
        llm_model="gpt-4o-mini",
        llm_timeout_seconds=30.0,
    )
    client = TestClient(create_app(settings))

    health_times: list[float] = []
    impact_times: list[float] = []
    status_codes: list[int] = []

    for _ in range(runs):
        t0 = time.perf_counter()
        hr = client.get("/api/health")
        health_times.append(time.perf_counter() - t0)
        if hr.status_code != 200:
            raise RuntimeError(f"/api/health failed: {hr.status_code} {hr.text}")

        t1 = time.perf_counter()
        ir = client.get("/api/impact")
        impact_times.append(time.perf_counter() - t1)
        status_codes.append(ir.status_code)
        if ir.status_code != 200:
            raise RuntimeError(f"/api/impact failed: {ir.status_code} {ir.text}")

    return {
        "runs": runs,
        "health_ms": {
            "all": [ms(x) for x in health_times],
            "median": ms(statistics.median(health_times)),
        },
        "impact_ms": {
            "all": [ms(x) for x in impact_times],
            "cold": ms(impact_times[0]),
            "warm_median": ms(statistics.median(impact_times[1:])) if len(impact_times) > 1 else ms(impact_times[0]),
            "median": ms(statistics.median(impact_times)),
            "mean": ms(statistics.mean(impact_times)),
            "min": ms(min(impact_times)),
            "max": ms(max(impact_times)),
        },
        "status_codes": status_codes,
    }


def main() -> None:
    label = sys.argv[1] if len(sys.argv) > 1 else "baseline"
    repo = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else DEFAULT_REPO
    if not repo.is_dir():
        sys.exit(f"Repo not found: {repo}")

    report = {
        "label": label,
        "repo": str(repo),
        "python": sys.version.split()[0],
        "analyse": measure_analyse(repo),
        "api": measure_api(repo),
    }

    out_path = OUT_DIR / f"{label}.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nSaved {out_path}")


if __name__ == "__main__":
    main()
