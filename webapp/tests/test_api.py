"""Tests for Branch Impact Preview web backend (risk rules, edge cases, caching, mocked LLM)."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from fastapi.testclient import TestClient

WEBAPP_ROOT = Path(__file__).resolve().parent.parent
if str(WEBAPP_ROOT) not in sys.path:
    sys.path.insert(0, str(WEBAPP_ROOT))

from backend.config import Settings
from backend.llm import AI_LABEL, clear_explain_cache
from backend.main import create_app
from backend.risk import assess_risk
from backend.service import clear_analysis_cache

SAMPLE_FILES = {
    "app/crud.py": (
        "def create_item(name):\n"
        "    return name\n\n\n"
        "def helper_only(x):\n"
        "    return x + 1\n\n\n"
        "def secret_unrelated():\n"
        "    return 'SHOULD_NOT_BE_SENT'\n"
    ),
    "app/api.py": (
        "from fastapi import APIRouter\n"
        "from app import crud\n\n"
        "router = APIRouter(prefix='/items')\n\n\n"
        "@router.post('/')\n"
        "def add_item(name):\n"
        "    return crud.create_item(name)\n"
    ),
    "tests/test_api.py": (
        "def test_add_item(client):\n"
        "    client.post(f'{API}/items/', json={})\n"
    ),
}


def git_run(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


class RiskRulesTest(unittest.TestCase):
    def test_high_risk_when_non_test_caller_and_no_tests(self):
        result = assess_risk(
            non_test_callers=[{"file": "app/api.py", "line": 9, "in": "add", "confidence": "likely"}],
            routes=[],
            related_tests=[],
        )
        self.assertEqual(result["level"], "High")
        self.assertIn("1 non-test caller", result["reason"])
        self.assertIn("no related tests", result["reason"])

    def test_high_risk_when_route_and_no_tests(self):
        result = assess_risk(
            non_test_callers=[],
            routes=[{"method": "POST", "path": "/items/"}],
            related_tests=[],
        )
        self.assertEqual(result["level"], "High")
        self.assertIn("1 API route", result["reason"])

    def test_medium_risk_when_exposure_and_related_tests(self):
        result = assess_risk(
            non_test_callers=[{"file": "app/api.py", "line": 9, "in": "add", "confidence": "likely"}],
            routes=[{"method": "POST", "path": "/items/"}],
            related_tests=["tests/test_api.py:2"],
        )
        self.assertEqual(result["level"], "Medium")
        self.assertIn("1 related test", result["reason"])

    def test_low_risk_otherwise(self):
        result = assess_risk(non_test_callers=[], routes=[], related_tests=[])
        self.assertEqual(result["level"], "Low")
        self.assertIn("No non-test callers or API routes", result["reason"])

        test_only = assess_risk(non_test_callers=[], routes=[], related_tests=["tests/test_x.py:3"])
        self.assertEqual(test_only["level"], "Low")
        self.assertIn("1 related test", test_only["reason"])


class _FakeHTTPResponse:
    def __init__(self, data: dict):
        self._bytes = json.dumps(data).encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class ApiEndpointTest(unittest.TestCase):
    def setUp(self):
        clear_analysis_cache()
        clear_explain_cache()
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        for rel, content in SAMPLE_FILES.items():
            path = self.repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        git_run(self.repo, "init")
        git_run(self.repo, "add", ".")
        git_run(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "init")

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, rel: str, old: str, new: str) -> None:
        path = self.repo / rel
        path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")

    def make_settings(self, **overrides) -> Settings:
        base = dict(
            repo_path=str(self.repo),
            base_ref="HEAD",
            llm_base_url="https://llm.example.test/v1",
            llm_api_key="",
            llm_model="test-model",
            llm_timeout_seconds=10.0,
        )
        base.update(overrides)
        return Settings(**base)

    def test_health_never_leaks_api_key(self):
        client = TestClient(create_app(self.make_settings(llm_api_key="sk-secret-123")))
        resp = client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertTrue(data["repo_configured"])
        self.assertTrue(data["repo_exists"])
        self.assertTrue(data["llm_configured"])
        self.assertNotIn("sk-secret-123", resp.text)

    def test_impact_clean_repo_returns_empty_list(self):
        client = TestClient(create_app(self.make_settings()))
        resp = client.get("/api/impact")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["summary"]["total"], 0)
        self.assertEqual(data["functions"], [])

    def test_impact_caches_and_invalidates_on_edit_or_refresh(self):
        self.edit("app/crud.py", "return name", "return name.strip()")
        client = TestClient(create_app(self.make_settings()))

        first = client.get("/api/impact").json()
        self.assertFalse(first["cached"])
        self.assertEqual(first["summary"]["total"], 1)

        second = client.get("/api/impact").json()
        self.assertTrue(second["cached"])

        forced = client.get("/api/impact?refresh=true").json()
        self.assertFalse(forced["cached"])

        # Editing another function invalidates the fingerprint automatically.
        self.edit("app/crud.py", "return x + 1", "return x + 99")
        after_edit = client.get("/api/impact").json()
        self.assertFalse(after_edit["cached"])
        self.assertEqual(after_edit["summary"]["total"], 2)

    def test_impact_returns_all_risk_levels_without_ast_objects(self):
        # Add an un-tested caller so High risk is still exercised with transitive tracing.
        (self.repo / "app" / "job.py").write_text(
            "from app import crud\n\ndef run_job():\n    return crud.helper_only(5)\n",
            encoding="utf-8",
        )
        self.edit("app/crud.py", "return name", "return name.strip()")
        self.edit("app/api.py", "crud.create_item(name)", "crud.create_item(name.lower())")
        self.edit("app/crud.py", "return x + 1", "return x + 2")
        (self.repo / "app" / "standalone.py").write_text("def solo():\n    return 42\n", encoding="utf-8")

        client = TestClient(create_app(self.make_settings()))
        resp = client.get("/api/impact")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["prototype"])
        self.assertGreaterEqual(data["summary"]["risk_high"], 1)
        self.assertGreaterEqual(data["summary"]["risk_medium"], 1)
        self.assertGreaterEqual(data["summary"]["risk_low"], 1)

        by_name = {f["name"]: f for f in data["functions"]}
        self.assertEqual(by_name["helper_only"]["risk"]["level"], "High")
        self.assertEqual(by_name["create_item"]["risk"]["level"], "Medium")
        self.assertEqual(by_name["add_item"]["risk"]["level"], "Medium")
        self.assertEqual(by_name["solo"]["risk"]["level"], "Low")
        self.assertEqual(by_name["add_item"]["routes"], [{"method": "POST", "path": "/items/"}])

    def test_impact_syntax_error_returns_warning_without_crashing(self):
        (self.repo / "broken.py").write_text("def oops(:\n    pass\n", encoding="utf-8")
        client = TestClient(create_app(self.make_settings()))
        resp = client.get("/api/impact")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertGreaterEqual(data["summary"]["warnings"], 1)
        self.assertTrue(any("broken.py" in w for w in data["warnings"]))

    def test_impact_rejects_repo_and_repo_path_query_params(self):
        client = TestClient(create_app(self.make_settings()))
        for qs in ("repo=C:/Windows", "repo_path=C:/Windows"):
            resp = client.get(f"/api/impact?{qs}")
            self.assertEqual(resp.status_code, 400)
            self.assertIn("REPO_PATH", resp.json()["detail"])

    def test_impact_missing_repo_and_non_git_dir_return_json_errors(self):
        client = TestClient(create_app(self.make_settings(repo_path="")))
        resp = client.get("/api/impact")
        self.assertEqual(resp.status_code, 503)
        self.assertIn("REPO_PATH", resp.json()["detail"])

        with tempfile.TemporaryDirectory() as non_git:
            client2 = TestClient(create_app(self.make_settings(repo_path=non_git)))
            resp2 = client2.get("/api/impact")
            self.assertEqual(resp2.status_code, 500)
            self.assertIn("error", resp2.json())

    def test_explain_requires_valid_id_consent_and_key(self):
        self.edit("app/crud.py", "return name", "return name.strip()")

        client = TestClient(create_app(self.make_settings(llm_api_key="sk-test")))
        blank_id = client.post("/api/explain", json={"function_id": "   ", "confirm_send": True})
        self.assertEqual(blank_id.status_code, 400)

        no_consent = client.post("/api/explain", json={"function_id": "abc", "confirm_send": False})
        self.assertEqual(no_consent.status_code, 400)

        omitted_consent = client.post("/api/explain", json={"function_id": "abc"})
        self.assertEqual(omitted_consent.status_code, 400)

        client_nokey = TestClient(create_app(self.make_settings(llm_api_key="")))
        self.assertEqual(client_nokey.get("/api/impact").status_code, 200)
        missing_key = client_nokey.post("/api/explain", json={"function_id": "abc", "confirm_send": True})
        self.assertEqual(missing_key.status_code, 503)

        unknown = client.post("/api/explain", json={"function_id": "doesnotexist", "confirm_send": True})
        self.assertEqual(unknown.status_code, 404)

    def test_explain_mocked_llm_minimal_payload_cache_and_fenced_json(self):
        self.edit("app/crud.py", "return name", "return name.strip()")
        client = TestClient(create_app(self.make_settings(llm_api_key="sk-mock-key")))
        fn_id = client.get("/api/impact").json()["functions"][0]["id"]

        calls = 0
        captured = {}

        def fake_urlopen(req, timeout=10):
            nonlocal calls
            calls += 1
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["body"] = json.loads(req.data.decode("utf-8"))
            fenced = (
                "```json\n"
                + json.dumps({
                    "explanation": "Stripping whitespace may affect callers expecting raw input.",
                    "suggested_tests": ["Test create_item with leading/trailing spaces."],
                })
                + "\n```"
            )
            return _FakeHTTPResponse({"choices": [{"message": {"content": fenced}}]})

        with patch("backend.llm.urllib.request.urlopen", side_effect=fake_urlopen):
            r1 = client.post("/api/explain", json={"function_id": fn_id, "confirm_send": True})
            r2 = client.post("/api/explain", json={"function_id": fn_id, "confirm_send": True})
            r3 = client.post("/api/explain", json={"function_id": fn_id, "confirm_send": True, "force_refresh": True})

        self.assertEqual(r1.status_code, 200)
        self.assertFalse(r1.json()["cached"])
        self.assertTrue(r2.json()["cached"])
        self.assertFalse(r3.json()["cached"])
        self.assertEqual(calls, 2)  # r2 hit cache!

        data = r1.json()
        self.assertEqual(data["label"], AI_LABEL)
        self.assertEqual(data["risk_level"], "Medium")
        self.assertTrue(data["risk_label_unchanged"])
        self.assertEqual(data["sent_summary"]["direct_callers_sent"], 1)
        self.assertEqual(data["suggested_tests"], ["Test create_item with leading/trailing spaces."])

        self.assertEqual(captured["url"], "https://llm.example.test/v1/chat/completions")
        self.assertEqual(captured["auth"], "Bearer sk-mock-key")
        sent_user_prompt = captured["body"]["messages"][1]["content"]
        self.assertIn("def create_item", sent_user_prompt)
        self.assertIn("app/api.py", sent_user_prompt)
        self.assertNotIn("SHOULD_NOT_BE_SENT", sent_user_prompt)
        self.assertNotIn("secret_unrelated", sent_user_prompt)

    def test_explain_caps_large_function_and_many_callers(self):
        big_body = "\n".join(f"    x = {i}" for i in range(150))
        (self.repo / "big.py").write_text(f"def giant():\n{big_body}\n    return x\n", encoding="utf-8")
        caller_lines = "\n".join(f"def c{i}():\n    return giant()\n" for i in range(30))
        (self.repo / "callers.py").write_text(caller_lines, encoding="utf-8")

        client = TestClient(create_app(self.make_settings(llm_api_key="sk-cap")))
        impact_data = client.get("/api/impact").json()
        giant = next(f for f in impact_data["functions"] if f["name"] == "giant")

        def fake_urlopen(_req, timeout=10):
            return _FakeHTTPResponse({"choices": [{"message": {"content": "Plain text review."}}]})

        with patch("backend.llm.urllib.request.urlopen", side_effect=fake_urlopen):
            resp = client.post("/api/explain", json={"function_id": giant["id"], "confirm_send": True})

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["sent_summary"]["snippet_truncated"])
        self.assertEqual(data["sent_summary"]["direct_callers_sent"], 25)
        self.assertEqual(data["sent_summary"]["direct_callers_total"], 30)
        self.assertEqual(data["explanation"], "Plain text review.")
        self.assertEqual(data["suggested_tests"], [])

    def test_explain_removed_function_and_invalid_provider_errors(self):
        self.edit("app/crud.py", "\n\ndef helper_only(x):\n    return x + 1\n", "")
        client = TestClient(create_app(self.make_settings(llm_api_key="sk-rm")))
        removed = next(f for f in client.get("/api/impact").json()["functions"] if f["kind"] == "removed")

        captured = {}

        def fake_urlopen(req, timeout=10):
            captured["prompt"] = json.loads(req.data.decode("utf-8"))["messages"][1]["content"]
            return _FakeHTTPResponse({"choices": [{"message": {"content": '{"explanation":"Removed.","suggested_tests":[]}'}}]})

        with patch("backend.llm.urllib.request.urlopen", side_effect=fake_urlopen):
            ok = client.post("/api/explain", json={"function_id": removed["id"], "confirm_send": True})
        self.assertEqual(ok.status_code, 200)
        self.assertIn("def helper_only", captured["prompt"])

        # Reject non-http(s) base URL
        bad_scheme = TestClient(create_app(self.make_settings(llm_base_url="file:///etc/passwd", llm_api_key="sk")))
        r_bad = bad_scheme.post("/api/explain", json={"function_id": removed["id"], "confirm_send": True})
        self.assertEqual(r_bad.status_code, 502)

        # Provider network failure -> clean 502 JSON
        with patch("backend.llm.urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            r_down = client.post(
                "/api/explain",
                json={"function_id": removed["id"], "confirm_send": True, "force_refresh": True},
            )
        self.assertEqual(r_down.status_code, 502)
        self.assertIn("detail", r_down.json())


if __name__ == "__main__":
    unittest.main()
