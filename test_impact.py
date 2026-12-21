import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from impact import analyse, html_report, json_report, report

FILES = {
    "app/crud.py": "def create_item(name):\n    return name\n\n\ndef unused():\n    return 1\n",
    "app/api.py": (
        "from fastapi import APIRouter\nfrom app import crud\n\n"
        "router = APIRouter(prefix='/items')\n\n\n"
        "@router.post('/')\ndef add(name):\n    return crud.create_item(name)\n"
    ),
    "tests/test_api.py": (
        "def test_add(client):\n    client.post(f'{API}/items/', json={})\n"
    ),
}

SCRIPT = Path(__file__).with_name("impact.py")


def run(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True,
    )


class ImpactTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        for name, text in FILES.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        run(self.repo, "init")
        run(self.repo, "add", ".")
        run(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "start")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def edit(self, name, old, new):
        path = self.repo / name
        path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")

    def changes(self, **kwargs):
        return {c["name"]: c for c in analyse(self.repo, **kwargs)[0]}

    def test_modified_function_lists_exact_caller_and_transitive_route_test(self):
        self.edit("app/crud.py", "return name", "return name.strip()")
        found = self.changes()
        self.assertEqual(list(found), ["create_item"])
        item = found["create_item"]
        caller = item["callers"][0]
        self.assertEqual((caller["in"], caller["confidence"], caller["confidence_level"]), ("add", "exact", "high"))
        self.assertEqual(caller["hop"], 1)
        # Transitive hop reaches POST /items/ -> tests/test_api.py:2
        self.assertEqual(item["tests"], ["tests/test_api.py:2"])
        self.assertEqual(item["pytest_command"], "pytest tests/test_api.py::test_add")
        self.assertEqual(item["risk"]["level"], "medium")

    def test_max_depth_1_returns_direct_only(self):
        self.edit("app/crud.py", "return name", "return name.strip()")
        item = self.changes(max_depth=1)["create_item"]
        # With max_depth=1, add is found (hop 1), its route test is attached via add's route
        self.assertTrue(all(c["hop"] == 1 for c in item["callers"]))

    def test_import_aware_exact_vs_name_only_and_aliases(self):
        self.write(
            "app/aliased_sym.py",
            "from app.crud import create_item as make_it\n\ndef go():\n    return make_it('a')\n",
        )
        self.write(
            "app/aliased_mod.py",
            "import app.crud as c\n\ndef run_it():\n    return c.create_item('b')\n",
        )
        self.write(
            "app/unrelated.py",
            "class Fake:\n    def create_item(self, x):\n        return x\n\ndef f():\n    return Fake().create_item('z')\n",
        )
        self.edit("app/crud.py", "return name", "return name.strip()")
        callers = {c["file"]: c for c in self.changes()["create_item"]["callers"]}
        self.assertEqual(callers["app/api.py"]["confidence"], "exact")
        self.assertEqual(callers["app/aliased_sym.py"]["confidence"], "exact")
        self.assertEqual(callers["app/aliased_mod.py"]["confidence"], "exact")
        self.assertEqual(callers["app/unrelated.py"]["confidence"], "name-only")
        self.assertEqual(callers["app/unrelated.py"]["confidence_level"], "low")

    def test_transitive_indirect_callers_and_cycle_prevention(self):
        self.write("app/layer1.py", "def core(x):\n    return x\n")
        self.write("app/layer2.py", "from app.layer1 import core\n\ndef mid(x):\n    return core(x)\n")
        self.write("app/layer3.py", "from app.layer2 import mid\n\ndef top(x):\n    return mid(x)\n")
        self.write("app/cyc_a.py", "from app.cyc_b import b\n\ndef a(x):\n    return b(x)\n")
        self.write("app/cyc_b.py", "from app.cyc_a import a\n\ndef b(x):\n    return a(x)\n")
        run(self.repo, "add", ".")
        run(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "layers")

        self.edit("app/layer1.py", "return x", "return x + 1")
        self.edit("app/cyc_a.py", "return b(x)", "return b(x) + 1")
        found = self.changes(max_depth=2)

        core_callers = {c["in"]: c for c in found["core"]["callers"]}
        self.assertEqual(core_callers["mid"]["hop"], 1)
        self.assertEqual(core_callers["top"]["hop"], 2)
        self.assertEqual(
            core_callers["top"]["path"],
            ["app/layer1.py:core", "app/layer2.py:mid", "app/layer3.py:top"],
        )
        # Cycle between a <-> b terminates cleanly
        self.assertIn("b", {c["in"] for c in found["a"]["callers"]})

    def test_changed_route_finds_test_by_url(self):
        self.edit("app/api.py", "crud.create_item(name)", "crud.create_item(name.lower())")
        add = self.changes()["add"]
        self.assertEqual(add["routes"], [("post", "/items/")])
        self.assertEqual(add["tests"], ["tests/test_api.py:2"])
        self.assertEqual(add["pytest_command"], "pytest tests/test_api.py::test_add")

    def test_indirect_test_via_helper_module(self):
        self.write("app/svc.py", "def make_thing():\n    return 1\n")
        self.write(
            "tests/utils/helper.py",
            "from app.svc import make_thing\n\ndef build_random():\n    return make_thing()\n",
        )
        self.write(
            "tests/test_svc.py",
            "from tests.utils.helper import build_random\n\ndef test_flow():\n    assert build_random() == 1\n",
        )
        run(self.repo, "add", ".")
        run(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "helper")

        self.edit("app/svc.py", "return 1", "return 2")
        svc = self.changes(max_depth=2)["make_thing"]
        self.assertIn("tests/utils/helper.py:4", svc["tests"])
        self.assertIn("tests/test_svc.py:4", svc["tests"])
        # pytest command targets real test function, not helper module
        self.assertEqual(svc["pytest_command"], "pytest tests/test_svc.py::test_flow")

    def test_removed_function(self):
        self.edit("app/crud.py", "\n\ndef unused():\n    return 1\n", "")
        self.assertEqual(self.changes()["unused"]["kind"], "removed")

    def test_new_untracked_file(self):
        self.write("new.py", "def hello():\n    pass\n")
        c = self.changes()["hello"]
        self.assertEqual(c["kind"], "added")
        self.assertEqual(c["symbol_kind"], "function")
        self.assertEqual(c["risk"]["level"], "low")

    def test_clean_repo(self):
        self.assertIn("No changed Python symbols", report(*analyse(self.repo)))

    def test_constant_class_field_and_method_detection(self):
        self.write(
            "app/config.py",
            "MAX_RETRIES = 3\n\n\nclass Settings:\n    TIMEOUT: int = 10\n\n    def load(self):\n        return self.TIMEOUT\n",
        )
        self.write(
            "app/worker.py",
            "from app.config import MAX_RETRIES, Settings\n\ndef run():\n    return MAX_RETRIES + Settings.TIMEOUT\n",
        )
        run(self.repo, "add", ".")
        run(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "cfg")

        self.edit("app/config.py", "MAX_RETRIES = 3", "MAX_RETRIES = 5")
        self.edit("app/config.py", "TIMEOUT: int = 10", "TIMEOUT: int = 30")
        self.edit("app/config.py", "return self.TIMEOUT", "return self.TIMEOUT + 1")

        data = json_report(*analyse(self.repo))
        by_name = {c["name"]: c for c in data["changes"]}
        self.assertEqual(by_name["MAX_RETRIES"]["kind"], "constant")
        self.assertEqual(by_name["Settings.TIMEOUT"]["kind"], "class_field")
        self.assertEqual(by_name["Settings.load"]["kind"], "method")
        self.assertEqual(by_name["MAX_RETRIES"]["callers"][0]["confidence"], "exact")
        self.assertEqual(by_name["Settings.TIMEOUT"]["callers"][0]["confidence"], "exact")

    def test_impactrc_ignore_paths_critical_routes_and_max_depth(self):
        self.write("app/migrations/001.py", "def migrate():\n    pass\n")
        self.write(
            ".impactrc.json",
            json.dumps({
                "ignore_paths": ["**/migrations/**"],
                "critical_routes": ["/items"],
                "max_depth": 1,
            }),
        )
        run(self.repo, "add", ".")
        run(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "rc")

        self.edit("app/migrations/001.py", "pass", "return 1")
        self.edit("app/api.py", "crud.create_item(name)", "crud.create_item(name.upper())")

        found = self.changes()
        self.assertNotIn("migrate", found)
        self.assertEqual(found["add"]["max_depth"], 1)
        self.assertEqual(found["add"]["risk"]["level"], "high")
        self.assertTrue(found["add"]["risk"]["critical_route"])
        self.assertIn("critical route", found["add"]["risk"]["reason"])

    def test_invalid_impactrc_warns_without_crashing(self):
        self.write(".impactrc.json", "{not valid json")
        _changes, warnings = analyse(self.repo)
        self.assertTrue(any(".impactrc.json" in w for w in warnings))

    def test_json_flag_and_fail_on_ci_gating(self):
        self.edit("app/crud.py", "return name", "return name.strip()")

        # Medium risk -> --fail-on high exits 0, --fail-on medium exits 1
        ok_proc = run_cli("--repo", str(self.repo), "--json", "--fail-on", "high")
        self.assertEqual(ok_proc.returncode, 0, ok_proc.stderr)
        payload = json.loads(ok_proc.stdout)
        self.assertEqual(payload["summary"]["total"], 1)
        self.assertEqual(payload["summary"]["risk_medium"], 1)
        self.assertEqual(payload["pytest_command"], "pytest tests/test_api.py::test_add")
        self.assertEqual(payload["changes"][0]["kind"], "function")
        self.assertEqual(payload["changes"][0]["change"], "modified")
        self.assertNotIn("node", payload["changes"][0])

        fail_proc = run_cli("--repo", str(self.repo), "--json", "--fail-on", "medium")
        self.assertEqual(fail_proc.returncode, 1)

    def test_html_flag_writes_self_contained_report(self):
        self.edit("app/crud.py", "return name", "return name.strip()")
        out = self.repo / "report.html"
        proc = run_cli("--repo", str(self.repo), "--html", str(out))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(f"Saved {out}", proc.stdout)
        page = out.read_text(encoding="utf-8")
        self.assertIn("<!DOCTYPE html>", page)
        self.assertIn("<strong>Changed functions:</strong> 1", page)
        self.assertIn("Modified: 1", page)
        self.assertIn('<section class="card">', page)
        self.assertIn("<code>create_item</code>", page)
        self.assertIn("exact / high", page)
        self.assertIn("pytest tests/test_api.py::test_add", page)
        self.assertIn("Matched by name and URL", page)
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)

    def test_html_report_escapes_text(self):
        evil = '<script>alert("x")</script> & \'y\''
        escaped = "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; &#x27;y&#x27;"
        changes = [{
            "name": evil,
            "kind": "modified",
            "symbol_kind": "function",
            "file": f"app/{evil}.py",
            "routes": [("get", f"/{evil}")],
            "indirect_routes": [],
            "callers": [{
                "file": f"other/{evil}.py",
                "line": 3,
                "in": evil,
                "confidence": "exact",
                "confidence_level": "high",
                "hop": 1,
                "path": [evil],
            }],
            "tests": [f"tests/{evil}.py:5"],
            "test_details": [],
            "pytest_command": f"pytest tests/{evil}.py",
            "risk": {"level": "medium", "reason": evil, "critical_route": False},
        }]
        page = html_report(changes, [f"warn {evil}"])
        self.assertNotIn("<script>", page)
        self.assertIn(f"<code>{escaped}</code>", page)
        self.assertIn(f"app/{escaped}.py", page)
        self.assertIn(f"/{escaped}", page)
        self.assertIn(f"other/{escaped}.py:3", page)
        self.assertIn(f"tests/{escaped}.py:5", page)
        self.assertIn(f"warn {escaped}", page)

    def test_bad_html_path_exits_cleanly(self):
        proc = run_cli("--repo", str(self.repo), "--html", str(self.repo / "no_such_dir" / "r.html"))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
