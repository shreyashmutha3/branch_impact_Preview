"""Stage 2 risk rules for Branch Impact Preview.

Rules (from PIPELINE.md Stage 2):
- High: has non-test callers or an API route, and no related tests.
- Medium: has non-test callers or an API route, and related tests.
- Low: otherwise.
"""
from typing import Any


def _plural(count: int, singular: str) -> str:
    return f"{count} {singular}" if count == 1 else f"{count} {singular}s"


def assess_risk(
    non_test_callers: list[dict[str, Any]],
    routes: list[dict[str, str]],
    related_tests: list[str],
) -> dict[str, str]:
    caller_count = len(non_test_callers)
    route_count = len(routes)
    test_count = len(related_tests)

    has_exposure = caller_count > 0 or route_count > 0
    has_tests = test_count > 0

    exposure_parts: list[str] = []
    if caller_count:
        exposure_parts.append(_plural(caller_count, "non-test caller"))
    if route_count:
        exposure_parts.append(_plural(route_count, "API route"))
    exposure_text = " and ".join(exposure_parts)

    if has_exposure and not has_tests:
        return {
            "level": "High",
            "reason": f"Has {exposure_text}, and no related tests were found.",
        }
    if has_exposure and has_tests:
        return {
            "level": "Medium",
            "reason": f"Has {exposure_text}, with {_plural(test_count, 'related test')} found (not coverage).",
        }
    if has_tests:
        return {
            "level": "Low",
            "reason": f"No non-test callers or API routes found; {_plural(test_count, 'related test')} matched.",
        }
    return {
        "level": "Low",
        "reason": "No non-test callers or API routes found.",
    }
