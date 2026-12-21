#!/usr/bin/env python3
"""Branch Impact Preview: local-first change impact analysis for Python repos.

Python standard library + Git only. No AI models, no network calls, and the
analysed repository's code is never executed.

Heuristic and name-only matches are always labelled as such; treat results as
candidates to verify rather than proof of safety.
"""
import argparse
import ast
from collections import deque
import fnmatch
import html
import json
import re
import subprocess
import sys
from pathlib import Path

HTTP = {"get", "post", "put", "patch", "delete"}
SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__", "site-packages"}
RISK_RANK = {"low": 1, "medium": 2, "high": 3}
CONSTANT_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
DEFAULT_CONFIG = {
    "ignore_paths": [],
    "critical_routes": [],
    "max_depth": 2,
}


# ---------------------------------------------------------------------------
# Git & config helpers
# ---------------------------------------------------------------------------

def git(repo, *args):
    result = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=off", *args],
        capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git command failed")
    return result.stdout


def load_config(repo, warnings):
    """Load optional .impactrc.json from repository root."""
    cfg = {
        "ignore_paths": list(DEFAULT_CONFIG["ignore_paths"]),
        "critical_routes": list(DEFAULT_CONFIG["critical_routes"]),
        "max_depth": DEFAULT_CONFIG["max_depth"],
    }
    cfg_path = Path(repo) / ".impactrc.json"
    if not cfg_path.is_file():
        return cfg
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as error:
        warnings.append(f"Could not read .impactrc.json: {error}")
        return cfg
    if not isinstance(raw, dict):
        warnings.append("Invalid .impactrc.json: expected a JSON object.")
        return cfg

    ignore = raw.get("ignore_paths")
    if isinstance(ignore, list) and all(isinstance(x, str) for x in ignore):
        cfg["ignore_paths"] = ignore
    elif ignore is not None:
        warnings.append("Invalid .impactrc.json: 'ignore_paths' must be a list of strings.")

    critical = raw.get("critical_routes")
    if isinstance(critical, list) and all(isinstance(x, str) for x in critical):
        cfg["critical_routes"] = critical
    elif critical is not None:
        warnings.append("Invalid .impactrc.json: 'critical_routes' must be a list of strings.")

    max_depth = raw.get("max_depth")
    if isinstance(max_depth, int) and not isinstance(max_depth, bool) and max_depth >= 1:
        cfg["max_depth"] = max_depth
    elif max_depth is not None:
        warnings.append("Invalid .impactrc.json: 'max_depth' must be an integer >= 1.")

    return cfg


def is_ignored(rel_path, ignore_patterns):
    """Match a POSIX relative path against .impactrc.json ignore_paths globs."""
    for pattern in ignore_patterns:
        norm = pattern.replace("\\", "/")
        if fnmatch.fnmatch(rel_path, norm):
            return True
        if norm.startswith("**/") and fnmatch.fnmatch(rel_path, norm[3:]):
            return True
        if norm.endswith("/") and rel_path.startswith(norm):
            return True
    return False


def changed_files(repo, base, ignore_patterns=()):
    """Return (old_path, new_path) pairs for changed Python files."""
    pairs = []
    for line in git(repo, "diff", "--name-status", "-M", base).splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status, old, new = parts[0][0], parts[1], parts[-1]
        if not (old.endswith(".py") or new.endswith(".py")):
            continue
        old_p = None if status == "A" else old
        new_p = None if status == "D" else new
        if new_p and is_ignored(new_p, ignore_patterns):
            continue
        if not new_p and old_p and is_ignored(old_p, ignore_patterns):
            continue
        pairs.append((old_p, new_p))
    for path in git(repo, "ls-files", "--others", "--exclude-standard").splitlines():
        if path.endswith(".py") and not is_ignored(path, ignore_patterns):
            pairs.append((None, path))
    return pairs


def changed_lines(repo, base, old, new):
    """Line numbers touched on each side of the diff: (old_set, new_set)."""
    before, after = set(), set()
    diff = git(repo, "diff", "--unified=0", "-M", base, "--", old, new)
    for m in re.finditer(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", diff, re.M):
        a, an, b, bn = (int(x) if x else 1 for x in m.groups())
        before.update(range(a, a + an))
        after.update(range(b, b + bn))
    return before, after


# ---------------------------------------------------------------------------
# AST symbol extraction (functions, methods, class fields, constants)
# ---------------------------------------------------------------------------

def functions(tree):
    """Yield (qualified_name, node) for every function and method."""
    def walk(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield prefix + child.name, child
                yield from walk(child, prefix + child.name + ".")
            elif isinstance(child, ast.ClassDef):
                yield from walk(child, prefix + child.name + ".")
            else:
                yield from walk(child, prefix)
    yield from walk(tree, "")


def symbols(tree):
    """Yield (qualified_name, node, symbol_kind) for functions, methods, class fields, and constants."""
    def walk(node, prefix, in_class=False):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = "method" if in_class else "function"
                qname = prefix + child.name
                yield qname, child, kind
                yield from walk(child, qname + ".", in_class=False)
            elif isinstance(child, ast.ClassDef):
                yield from walk(child, prefix + child.name + ".", in_class=True)
            elif in_class and isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
                yield prefix + child.target.id, child, "class_field"
            elif in_class and isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name):
                        yield prefix + target.id, child, "class_field"
            elif not prefix and isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
                if CONSTANT_RE.match(child.target.id):
                    yield child.target.id, child, "constant"
            elif not prefix and isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name) and CONSTANT_RE.match(target.id):
                        yield target.id, child, "constant"
            else:
                yield from walk(child, prefix, in_class=in_class)
    yield from walk(tree, "")


def span(node):
    decorators = getattr(node, "decorator_list", [])
    first = min([node.lineno] + [d.lineno for d in decorators])
    end = getattr(node, "end_lineno", None) or node.lineno
    return range(first, end + 1)


def parse(source, label, warnings):
    try:
        return ast.parse(source)
    except (SyntaxError, ValueError) as error:
        warnings.append(f"Could not parse {label}: {error}")
        return None


def find_changes(repo, base, warnings, ignore_patterns=()):
    changes = []
    for old, new in changed_files(repo, base, ignore_patterns):
        old_tree = new_tree = None
        if old:
            old_tree = parse(git(repo, "show", f"{base}:{old}"), old, warnings)
        if new:
            text = (repo / new).read_text(encoding="utf-8-sig", errors="replace")
            new_tree = parse(text, new, warnings)
            if new_tree is None:
                continue
        old_syms = {name: (node, skind) for name, node, skind in symbols(old_tree)} if old_tree else {}
        new_syms = {name: (node, skind) for name, node, skind in symbols(new_tree)} if new_tree else {}
        before, after = changed_lines(repo, base, old, new) if old and new else (set(), set())
        for name, (node, skind) in new_syms.items():
            if name not in old_syms:
                changes.append({
                    "name": name, "file": new, "node": node,
                    "kind": "added", "symbol_kind": skind,
                })
            elif after & set(span(node)) or before & set(span(old_syms[name][0])):
                changes.append({
                    "name": name, "file": new, "node": node,
                    "kind": "modified", "symbol_kind": skind,
                })
        for name, (node, skind) in old_syms.items():
            if name not in new_syms:
                changes.append({
                    "name": name, "file": new or old, "node": node,
                    "kind": "removed", "symbol_kind": skind,
                })
    return changes


def load_repo(repo, warnings, ignore_patterns=()):
    trees = {}
    for path in sorted(repo.rglob("*.py")):
        rel = path.relative_to(repo)
        if SKIP & set(rel.parts) or not path.is_file():
            continue
        rel_posix = rel.as_posix()
        if is_ignored(rel_posix, ignore_patterns):
            continue
        try:
            source = path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as error:
            warnings.append(f"Could not read {rel_posix}: {error}")
            continue
        tree = parse(source, rel_posix, warnings)
        if tree:
            trees[rel_posix] = tree
    return trees


def is_test(path):
    """True for any file inside tests/ or named test_*.py / *_test.py."""
    parts = path.split("/")
    return "tests" in parts or parts[-1].startswith("test_") or parts[-1].endswith("_test.py")


def is_test_case_file(path):
    """True for actual pytest test modules (not test utility/helper modules)."""
    name = path.split("/")[-1]
    return name.startswith("test_") or name.endswith("_test.py")


# ---------------------------------------------------------------------------
# Import-aware resolution & call graph
# ---------------------------------------------------------------------------

def file_to_module(rel_path):
    """Convert POSIX path like 'app/crud.py' or 'app/__init__.py' to dotted module."""
    p = rel_path[:-3] if rel_path.endswith(".py") else rel_path
    parts = [part for part in p.split("/") if part]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def module_matches(imported_mod, target_mod):
    """True when imported_mod refers to target_mod (exact or package-root suffix)."""
    if not imported_mod or not target_mod:
        return False
    if imported_mod == target_mod:
        return True
    # Support repos whose Python root is nested (e.g. backend/app/crud.py imported as app.crud).
    return target_mod.endswith("." + imported_mod)


def _resolve_relative_module(current_file, level, module):
    pkg_parts = current_file.split("/")[:-1]
    up = max(0, level - 1)
    if up > len(pkg_parts):
        return module or ""
    base_parts = pkg_parts[:len(pkg_parts) - up] if up else pkg_parts
    if module:
        return ".".join(base_parts + module.split("."))
    return ".".join(base_parts)


def build_import_map(tree, current_file):
    """Return dict mapping local alias -> ('module', mod_name) or ('symbol', mod_name, sym_name)."""
    bindings = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    bindings[alias.asname] = ("module", alias.name)
                else:
                    # `import a.b` binds `a` in scope; store both full and top-level safely.
                    top = alias.name.split(".")[0]
                    bindings[top] = ("module", top)
                    if "." in alias.name:
                        bindings[alias.name] = ("module", alias.name)
        elif isinstance(node, ast.ImportFrom):
            base_mod = (
                _resolve_relative_module(current_file, node.level, node.module)
                if node.level > 0
                else (node.module or "")
            )
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                bindings[local] = ("symbol", base_mod, alias.name)
    return bindings


def imported_names(tree):
    """Backward-compatible helper returning set of imported local names."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add((alias.asname or alias.name).split(".")[-1])
    return names


def call_name(node):
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def dotted_chain(expr):
    """Extract dotted attribute chain like ('crud', 'create_item') from AST expression."""
    parts = []
    cur = expr
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return tuple(reversed(parts))
    return None


def _build_file_index(trees):
    """Precompute owners, imports, routes, and function nodes once per file."""
    index = {}
    for path, tree in trees.items():
        owner = {}
        func_nodes = {}
        for name, func in functions(tree):
            func_nodes[name] = func
            for node in ast.walk(func):
                owner[node] = name  # inner functions visited last and win
        index[path] = {
            "tree": tree,
            "module": file_to_module(path),
            "imports": build_import_map(tree, path),
            "owner": owner,
            "funcs": func_nodes,
            "prefixes": router_prefixes(tree),
        }
    return index


def _classify_match(chain, target_file, target_qname, target_sym, target_mod,
                    caller_file, caller_enclosing, import_map, symbol_kind):
    """Classify a call or attribute reference as 'exact' (high) or 'name-only' (low) or None."""
    if not chain or chain[-1] != target_sym:
        return None

    target_parts = target_qname.split(".")
    target_class = target_parts[-2] if len(target_parts) > 1 else None
    is_constructor = (target_parts[-1] == "__init__" and target_class is not None)

    # Single bare name reference, e.g. create_item() or MAX_RETRIES or Item()
    if len(chain) == 1:
        name = chain[0]
        if caller_file == target_file:
            return "exact"
        binding = import_map.get(name)
        if binding and binding[0] == "symbol":
            _, mod, sym = binding
            if sym == target_sym and module_matches(mod, target_mod):
                return "exact"
            if sym == target_class and target_sym == target_class and module_matches(mod, target_mod):
                return "exact"
        return "name-only"

    # Qualified reference, e.g. crud.create_item(), a.b.create_item(), Item.STATUS, self.save()
    qualifier = chain[:-1]
    prefix_joined = ".".join(qualifier)

    # Direct same-file class/self reference
    if caller_file == target_file and target_class:
        if prefix_joined == target_class:
            return "exact"
        if prefix_joined in {"self", "cls"}:
            caller_parts = caller_enclosing.split(".")
            if target_class in caller_parts:
                return "exact"

    # Imported alias for symbol (e.g. `from app.crud import create_item as ci` doesn't apply here;
    # handle `from app import crud` -> `crud.create_item()` and `import app.crud as c` -> `c.create_item()`)
    head = qualifier[0]
    binding = import_map.get(head)
    if binding:
        if binding[0] == "module":
            resolved_mod = ".".join([binding[1], *qualifier[1:]]) if len(qualifier) > 1 else binding[1]
            # Could be module.func, module.Class.method, module.Class.field, or module.CONSTANT
            if module_matches(resolved_mod, target_mod):
                return "exact"
            if target_class and len(qualifier) >= 2 and qualifier[-1] == target_class:
                mod_part = ".".join([binding[1], *qualifier[1:-1]]) if len(qualifier) > 2 else binding[1]
                if module_matches(mod_part, target_mod):
                    return "exact"
        elif binding[0] == "symbol":
            _, mod, sym = binding
            if len(qualifier) == 1:
                # `from app import crud` -> `crud.create_item()`
                cand_mod = f"{mod}.{sym}" if mod else sym
                if module_matches(cand_mod, target_mod):
                    return "exact"
                # `from app.models import Item` -> `Item.STATUS` or `Item.method()`
                if target_class and sym == target_class and module_matches(mod, target_mod):
                    return "exact"
            else:
                cand_mod = ".".join([x for x in (mod, sym, *qualifier[1:]) if x])
                if module_matches(cand_mod, target_mod):
                    return "exact"

    # Also check full dotted `import app.crud` (stored under full key)
    full_binding = import_map.get(prefix_joined)
    if full_binding and full_binding[0] == "module" and module_matches(full_binding[1], target_mod):
        return "exact"

    # Handle constructor alias `from app.models import User as U` -> `U()`
    if is_constructor and len(qualifier) == 1:
        b = import_map.get(qualifier[0])
        if b and b[0] == "symbol" and b[2] == target_class and module_matches(b[1], target_mod):
            return "exact"

    return "name-only"


def _find_direct_refs(index, target_file, target_qname, symbol_kind="function"):
    """Find direct (hop 1) callers or references to one symbol with import-aware confidence."""
    parts = target_qname.split(".")
    target_sym = parts[-1]
    if target_sym == "__init__" and len(parts) > 1:
        target_sym = parts[-2]
    target_mod = file_to_module(target_file)
    is_value_symbol = symbol_kind in {"constant", "class_field"}

    found = []
    seen_sites = set()

    for path, meta in index.items():
        tree = meta["tree"]
        owner = meta["owner"]
        import_map = meta["imports"]

        for node in ast.walk(tree):
            chain = None
            fallback_name_only = False
            line = getattr(node, "lineno", 0)
            if isinstance(node, ast.Call):
                chain = dotted_chain(node.func)
                if chain is None and call_name(node) == target_sym:
                    chain = (target_sym,)
                    fallback_name_only = True
            elif is_value_symbol and isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                # Skip the definition itself
                if path == target_file and node.id == target_sym:
                    pass
                chain = (node.id,)
            elif is_value_symbol and isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
                chain = dotted_chain(node)
            else:
                continue

            if not chain or chain[-1] != target_sym:
                continue

            enclosing = owner.get(node, "<module>")
            if fallback_name_only:
                confidence = "name-only"
            else:
                confidence = _classify_match(
                    chain, target_file, target_qname, target_sym, target_mod,
                    path, enclosing, import_map, symbol_kind,
                )
            if confidence is None:
                continue

            # Also check alias calls where local name != target_sym (handled in second pass below)
            site_key = (path, line, enclosing)
            if site_key in seen_sites:
                continue
            seen_sites.add(site_key)
            found.append({
                "file": path,
                "line": line,
                "in": enclosing,
                "confidence": confidence,
                "confidence_level": "high" if confidence == "exact" else "low",
            })

        # Handle aliased imports: `from app.crud import create_item as ci` -> `ci(...)`
        aliases = {
            local for local, b in import_map.items()
            if b[0] == "symbol" and b[2] == target_sym and module_matches(b[1], target_mod) and local != target_sym
        }
        if aliases:
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in aliases:
                    enclosing = owner.get(node, "<module>")
                    site_key = (path, node.lineno, enclosing)
                    if site_key in seen_sites:
                        continue
                    seen_sites.add(site_key)
                    found.append({
                        "file": path,
                        "line": node.lineno,
                        "in": enclosing,
                        "confidence": "exact",
                        "confidence_level": "high",
                    })
                elif is_value_symbol and isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in aliases:
                    enclosing = owner.get(node, "<module>")
                    site_key = (path, node.lineno, enclosing)
                    if site_key in seen_sites:
                        continue
                    seen_sites.add(site_key)
                    found.append({
                        "file": path,
                        "line": node.lineno,
                        "in": enclosing,
                        "confidence": "exact",
                        "confidence_level": "high",
                    })

    # Prefer exact matches before name-only, then stable path/line order
    found.sort(key=lambda c: (0 if c["confidence"] == "exact" else 1, c["file"], c["line"]))
    return found


def find_callers(trees, change):
    """Backward-compatible helper returning direct (hop 1) callers."""
    index = _build_file_index(trees)
    refs = _find_direct_refs(index, change["file"], change["name"], change.get("symbol_kind", "function"))
    for ref in refs:
        ref["hop"] = 1
        ref["path"] = [f"{change['file']}:{change['name']}", f"{ref['file']}:{ref['in']}"]
    return refs


# ---------------------------------------------------------------------------
# FastAPI routes & URL test matching
# ---------------------------------------------------------------------------

def router_prefixes(tree):
    prefixes = {}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                and call_name(node.value) == "APIRouter"):
            for kw in node.value.keywords:
                if kw.arg == "prefix" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            prefixes[target.id] = kw.value.value
    return prefixes


def routes(node, tree):
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return []
    prefixes = router_prefixes(tree) if tree else {}
    result = []
    for dec in node.decorator_list:
        if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                and dec.func.attr in HTTP and dec.args
                and isinstance(dec.args[0], ast.Constant)):
            base = getattr(dec.func.value, "id", "")
            prefix = prefixes.get(base, "")
            result.append((dec.func.attr, str(prefix) + str(dec.args[0].value)))
    return result


def literal(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    return None


def route_tests(trees, method, path):
    """Tests that request this URL, e.g. client.get(f'{API}/items/{item.id}')."""
    return [d["target"] for d in route_test_details(trees, method, path)]


def route_test_details(trees, method, path):
    """Return [{target, file, line, in}] for tests requesting method + path."""
    core = "".join(
        "[^/]+" if part.startswith("{") else re.escape(part)
        for part in re.split(r"(\{[^}]*\})", path)
    )
    # Require a path boundary before the route so '/items/' doesn't match '/admin/items/'.
    boundary = r"(^|(?<=\})|(?=/))" if path.startswith("/") else r"(^|/|\})"
    if path == "/":
        pattern = r"(^|\})/(\?.*)?$"
    else:
        pattern = boundary + core + r"(\?.*)?$"

    found = []
    for file, tree in trees.items():
        if not is_test(file):
            continue
        owner = {}
        for name, func in functions(tree):
            for node in ast.walk(func):
                owner[node] = name
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and call_name(node) == method and node.args:
                url = literal(node.args[0])
                if url and re.search(pattern, url):
                    found.append({
                        "target": f"{file}:{node.lineno}",
                        "file": file,
                        "line": node.lineno,
                        "in": owner.get(node, "<module>"),
                    })
    return found


# ---------------------------------------------------------------------------
# Transitive BFS traversal, risk rules, pytest command
# ---------------------------------------------------------------------------

def _trace_impact(index, trees, change, max_depth=2):
    """Trace direct and indirect callers up to max_depth hops with cycle prevention."""
    start_key = (change["file"], change["name"])
    visited_symbols = {start_key}
    all_callers = []
    seen_caller_sites = set()
    indirect_routes = []
    seen_routes = {(m, p) for m, p in change["routes"]}
    test_details = []
    seen_tests = set()

    def record_test(target, file_path, line_no, enclosing, hop, path, via):
        if target in seen_tests:
            return
        seen_tests.add(target)
        test_details.append({
            "target": target,
            "file": file_path,
            "line": line_no,
            "in": enclosing,
            "hop": hop,
            "path": path,
            "via": via,
        })

    # Seed with direct route tests (hop 1)
    for method, path in change["routes"]:
        for td in route_test_details(trees, method, path):
            record_test(
                td["target"], td["file"], td["line"], td["in"], 1,
                [f"{change['file']}:{change['name']}", f"{td['file']}:{td['in']}"],
                f"{method.upper()} {path}",
            )

    queue = deque()
    queue.append((change["file"], change["name"], change.get("symbol_kind", "function"), 0,
                  [f"{change['file']}:{change['name']}"], None))

    while queue:
        cur_file, cur_name, cur_skind, cur_hop, cur_path, cur_conf = queue.popleft()
        if cur_hop >= max_depth:
            continue
        next_hop = cur_hop + 1
        refs = _find_direct_refs(index, cur_file, cur_name, cur_skind)
        for ref in refs:
            site = (ref["file"], ref["line"], ref["in"])
            if site in seen_caller_sites:
                continue
            seen_caller_sites.add(site)

            # Confidence degrades if any hop in the chain is name-only
            if cur_conf == "name-only" or ref["confidence"] == "name-only":
                eff_conf = "name-only"
            else:
                eff_conf = "exact"
            ref_path = cur_path + [f"{ref['file']}:{ref['in']}"]

            enriched = {
                "file": ref["file"],
                "line": ref["line"],
                "in": ref["in"],
                "confidence": eff_conf,
                "confidence_level": "high" if eff_conf == "exact" else "low",
                "hop": next_hop,
                "path": ref_path,
            }
            all_callers.append(enriched)

            if is_test(ref["file"]):
                record_test(
                    f"{ref['file']}:{ref['line']}", ref["file"], ref["line"],
                    ref["in"], next_hop, ref_path,
                    "direct" if next_hop == 1 else f"via {cur_name}",
                )
                # Expand test helper utilities (e.g. tests/utils/item.py:create_random_item)
                if not is_test_case_file(ref["file"]) and ref["in"] != "<module>" and next_hop < max_depth:
                    helper_key = (ref["file"], ref["in"])
                    if helper_key not in visited_symbols:
                        visited_symbols.add(helper_key)
                        queue.append((ref["file"], ref["in"], "function", next_hop, ref_path, eff_conf))
                continue

            # Check if this caller is an API route handler
            caller_meta = index.get(ref["file"])
            caller_node = caller_meta["funcs"].get(ref["in"]) if caller_meta else None
            if caller_node:
                for method, rpath in routes(caller_node, caller_meta["tree"]):
                    if (method, rpath) not in seen_routes:
                        seen_routes.add((method, rpath))
                        indirect_routes.append({
                            "method": method,
                            "path": rpath,
                            "file": ref["file"],
                            "in": ref["in"],
                            "hop": next_hop,
                            "path_trace": ref_path,
                        })
                    for td in route_test_details(trees, method, rpath):
                        record_test(
                            td["target"], td["file"], td["line"], td["in"], next_hop + 1,
                            ref_path + [f"{td['file']}:{td['in']}"],
                            f"{method.upper()} {rpath}",
                        )

            # Expand non-test caller function for next hop
            if ref["in"] != "<module>" and next_hop < max_depth:
                sym_key = (ref["file"], ref["in"])
                if sym_key not in visited_symbols:
                    visited_symbols.add(sym_key)
                    queue.append((ref["file"], ref["in"], "function", next_hop, ref_path, eff_conf))

    all_callers.sort(key=lambda c: (c["hop"], 0 if c["confidence"] == "exact" else 1, c["file"], c["line"]))
    test_details.sort(key=lambda t: (t["hop"], t["target"]))
    return all_callers, indirect_routes, test_details


def _plural(count, singular):
    return f"{count} {singular}" if count == 1 else f"{count} {singular}s"


def assess_risk(non_test_callers, all_routes, tests, critical_prefixes=()):
    """Stage 2 risk rules + .impactrc.json critical_routes override."""
    matched_critical = []
    for _method, path in all_routes:
        for prefix in critical_prefixes:
            if path.startswith(prefix):
                matched_critical.append(f"{path} (matches '{prefix}')")

    caller_count = len(non_test_callers)
    route_count = len(all_routes)
    test_count = len(tests)
    has_exposure = caller_count > 0 or route_count > 0

    parts = []
    if caller_count:
        parts.append(_plural(caller_count, "non-test caller"))
    if route_count:
        parts.append(_plural(route_count, "API route"))
    exposure_text = " and ".join(parts)

    if matched_critical:
        crit_text = ", ".join(dict.fromkeys(matched_critical))
        return {
            "level": "high",
            "reason": f"Touches critical route: {crit_text}.",
            "critical_route": True,
        }
    if has_exposure and not test_count:
        return {
            "level": "high",
            "reason": f"Has {exposure_text}, and no related tests found.",
            "critical_route": False,
        }
    if has_exposure and test_count:
        return {
            "level": "medium",
            "reason": f"Has {exposure_text}, with {_plural(test_count, 'related test')} found (not coverage).",
            "critical_route": False,
        }
    return {
        "level": "low",
        "reason": "No non-test callers or API routes found.",
        "critical_route": False,
    }


def build_pytest_command(test_details):
    """Build a copy-pasteable pytest command targeting real test files/functions."""
    targets = []
    seen = set()
    for td in test_details:
        file_path = td["file"]
        if not is_test_case_file(file_path):
            continue
        enclosing = td.get("in", "")
        if enclosing and enclosing.split(".")[-1].startswith("test_") and "." not in enclosing:
            target = f"{file_path}::{enclosing}"
        else:
            target = file_path
        if target not in seen:
            seen.add(target)
            targets.append(target)
    if not targets:
        return None
    return "pytest " + " ".join(sorted(targets))


def analyse(repo, base="HEAD", max_depth=None):
    repo = Path(git(repo, "rev-parse", "--show-toplevel").strip())
    if base != "HEAD":
        base = git(repo, "merge-base", base, "HEAD").strip()
    warnings = []
    config = load_config(repo, warnings)
    effective_depth = config["max_depth"] if max_depth is None else max(1, int(max_depth))
    ignore_patterns = config["ignore_paths"]
    critical_routes = config["critical_routes"]

    changes = find_changes(repo, base, warnings, ignore_patterns)
    trees = load_repo(repo, warnings, ignore_patterns)
    index = _build_file_index(trees)

    for change in changes:
        change["routes"] = routes(change["node"], trees.get(change["file"]))
        all_callers, indirect_routes, test_details = _trace_impact(
            index, trees, change, max_depth=effective_depth,
        )
        change["callers"] = all_callers
        change["indirect_routes"] = indirect_routes
        change["test_details"] = test_details
        change["tests"] = sorted({td["target"] for td in test_details})
        change["pytest_command"] = build_pytest_command(test_details)
        change["max_depth"] = effective_depth

        non_test_callers = [c for c in all_callers if not is_test(c["file"])]
        combined_routes = list(change["routes"]) + [(r["method"], r["path"]) for r in indirect_routes]
        change["risk"] = assess_risk(non_test_callers, combined_routes, change["tests"], critical_routes)

    return changes, list(dict.fromkeys(warnings))


# ---------------------------------------------------------------------------
# Report formatters (Markdown, JSON, self-contained HTML)
# ---------------------------------------------------------------------------

def _combined_pytest_command(changes):
    all_details = []
    for c in changes:
        all_details.extend(c.get("test_details", []))
    return build_pytest_command(all_details)


def json_report(changes, warnings):
    """Return JSON-serializable report dict with AST objects stripped."""
    items = []
    for c in changes:
        non_test_callers = [x for x in c["callers"] if not is_test(x["file"])]
        items.append({
            "name": c["name"],
            "file": c["file"],
            "change": c["kind"],
            "kind": c.get("symbol_kind", "function"),
            "risk": c.get("risk", {"level": "low", "reason": "", "critical_route": False}),
            "routes": [{"method": m.upper(), "path": p, "hop": 0} for m, p in c["routes"]]
                      + [{"method": r["method"].upper(), "path": r["path"], "hop": r["hop"],
                          "via": f"{r['file']}:{r['in']}", "path_trace": r["path_trace"]}
                         for r in c.get("indirect_routes", [])],
            "callers": [
                {
                    "file": x["file"],
                    "line": x["line"],
                    "in": x["in"],
                    "confidence": x["confidence"],
                    "confidence_level": x.get("confidence_level", "high" if x["confidence"] == "exact" else "low"),
                    "hop": x.get("hop", 1),
                    "path": x.get("path", []),
                }
                for x in non_test_callers
            ],
            "tests": c["tests"],
            "test_details": c.get("test_details", []),
            "pytest_command": c.get("pytest_command"),
        })

    return {
        "summary": {
            "total": len(changes),
            "added": sum(1 for c in changes if c["kind"] == "added"),
            "modified": sum(1 for c in changes if c["kind"] == "modified"),
            "removed": sum(1 for c in changes if c["kind"] == "removed"),
            "risk_high": sum(1 for c in changes if c.get("risk", {}).get("level") == "high"),
            "risk_medium": sum(1 for c in changes if c.get("risk", {}).get("level") == "medium"),
            "risk_low": sum(1 for c in changes if c.get("risk", {}).get("level") == "low"),
            "warnings": len(warnings),
        },
        "pytest_command": _combined_pytest_command(changes),
        "changes": items,
        "warnings": warnings,
        "limits": (
            "Static AST + Git analysis only. Import-aware matches are labelled exact (high confidence); "
            "unresolved same-name calls are labelled name-only (low confidence). "
            "Dynamic calls, aliases, and callbacks can still be missed. Related tests are not coverage."
        ),
    }


def report(changes, warnings):
    lines = ["# Branch Impact Preview", ""]
    if not changes:
        lines.append("No changed Python symbols found.")
    for c in changes:
        skind = c.get("symbol_kind", "function")
        risk = c.get("risk")
        risk_suffix = f" — **Risk: {risk['level'].upper()}** ({risk['reason']})" if risk else ""
        lines.append(f"## `{c['name']}` ({c['kind']} · {skind}) in `{c['file']}`{risk_suffix}")
        for method, path in c["routes"]:
            lines.append(f"- API route: {method.upper()} `{path}` (direct)")
        for r in c.get("indirect_routes", []):
            lines.append(f"- Indirect API route (hop {r['hop']}): {r['method'].upper()} `{r['path']}` via `{r['file']}:{r['in']}`")
        callers = [x for x in c["callers"] if not is_test(x["file"])]
        if callers:
            lines.append("- Possible callers:")
            for x in callers:
                hop = x.get("hop", 1)
                conf_lvl = x.get("confidence_level", "high" if x["confidence"] == "exact" else "low")
                trace = f" | path: `{' -> '.join(x['path'])}`" if hop > 1 and x.get("path") else ""
                lines.append(
                    f"  - `[hop {hop}]` `{x['file']}:{x['line']}` in `{x['in']}` "
                    f"({x['confidence']} / {conf_lvl}){trace}"
                )
        else:
            lines.append("- No direct or indirect callers found")
        if c["tests"]:
            lines.append("- Related tests: " + ", ".join(f"`{t}`" for t in c["tests"]))
        elif not is_test(c["file"]):
            lines.append("- **No related tests found**")
        if c.get("pytest_command"):
            lines.append(f"- Suggested command: `{c['pytest_command']}`")
        lines.append("")
    combined = _combined_pytest_command(changes)
    if combined:
        lines += ["## Suggested pytest command", f"```bash\n{combined}\n```", ""]
    if warnings:
        lines += ["## Warnings", *[f"- {w}" for w in warnings], ""]
    lines.append(
        "_Import-aware matches are labelled `exact` (high confidence); unresolved matches are labelled "
        "`name-only` (low confidence). Dynamic calls can be missed; related tests are not coverage._"
    )
    return "\n".join(lines)


def esc(text):
    return html.escape(str(text), quote=True)


def html_report(changes, warnings):
    counts = {kind: sum(1 for c in changes if c["kind"] == kind)
              for kind in ("added", "modified", "removed")}
    risk_counts = {lvl: sum(1 for c in changes if c.get("risk", {}).get("level") == lvl)
                   for lvl in ("high", "medium", "low")}
    combined_pytest = _combined_pytest_command(changes)
    parts = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Branch Impact Preview</title>",
        "<style>",
        "body{font-family:system-ui,-apple-system,sans-serif;max-width:58rem;margin:2rem auto;padding:0 1rem;color:#1f2328;line-height:1.5;background:#fff}",
        "h1{margin-bottom:.5rem}",
        "h2{margin:0 0 .5rem;font-size:1.1rem}",
        "code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.9em;background:#f3f4f6;padding:.1em .3em;border-radius:4px}",
        "pre{background:#f6f8fa;border:1px solid #d0d7de;border-radius:6px;padding:.6rem .8rem;overflow-x:auto}",
        ".summary{display:flex;flex-wrap:wrap;gap:.75rem 1.25rem;padding:.75rem 1rem;margin:1rem 0 1.5rem;background:#f6f8fa;border:1px solid #d0d7de;border-radius:6px}",
        ".card{border:1px solid #d0d7de;border-radius:6px;padding:1rem;margin:0 0 1rem}",
        ".warnings{border-color:#d4a72c;background:#fff8c5}",
        ".kind{font-weight:normal;color:#57606a}",
        ".risk{display:inline-block;font-size:.78rem;font-weight:700;padding:.1rem .45rem;border-radius:999px;margin-left:.4rem}",
        ".risk-high{background:#ffebe9;color:#cf222e;border:1px solid #ff8182}",
        ".risk-medium{background:#fff8c5;color:#7d4e00;border:1px solid #d4a72c}",
        ".risk-low{background:#dafbe1;color:#116329;border:1px solid #4ac26b}",
        ".reason{font-size:.9rem;color:#57606a;margin:.2rem 0 .5rem}",
        "ul{margin:.25rem 0 0;padding-left:1.25rem}",
        "footer{margin-top:1.5rem;font-size:.9rem;color:#57606a;font-style:italic}",
        "</style>",
        "</head>",
        "<body>",
        "<h1>Branch Impact Preview</h1>",
        '<div class="summary">',
        f"<span><strong>Changed functions:</strong> {len(changes)}</span>",
        f"<span>Added: {counts['added']}</span>",
        f"<span>Modified: {counts['modified']}</span>",
        f"<span>Removed: {counts['removed']}</span>",
        f"<span>High: {risk_counts['high']}</span>",
        f"<span>Medium: {risk_counts['medium']}</span>",
        f"<span>Low: {risk_counts['low']}</span>",
    ]
    if warnings:
        parts.append(f"<span>Warnings: {len(warnings)}</span>")
    parts.append("</div>")
    if combined_pytest:
        parts.append(f'<section class="card"><h2>Suggested pytest command</h2><pre><code>{esc(combined_pytest)}</code></pre></section>')
    if not changes:
        parts.append("<p>No changed Python symbols found.</p>")
    for c in changes:
        skind = c.get("symbol_kind", "function")
        risk = c.get("risk")
        risk_html = ""
        reason_html = ""
        if risk:
            lvl = risk["level"]
            risk_html = f'<span class="risk risk-{esc(lvl)}">{esc(lvl.upper())}</span>'
            reason_html = f'<p class="reason">{esc(risk["reason"])}</p>'
        parts.append('<section class="card">')
        parts.append(
            f"<h2><code>{esc(c['name'])}</code> "
            f'<span class="kind">({esc(c["kind"])} · {esc(skind)})</span> '
            f"in <code>{esc(c['file'])}</code> {risk_html}</h2>"
            f"{reason_html}"
        )
        parts.append("<ul>")
        for method, path in c["routes"]:
            parts.append(f"<li>API route: {esc(method.upper())} <code>{esc(path)}</code></li>")
        for r in c.get("indirect_routes", []):
            parts.append(
                f"<li>Indirect API route (hop {esc(r['hop'])}): {esc(r['method'].upper())} "
                f"<code>{esc(r['path'])}</code> via <code>{esc(r['file'])}:{esc(r['in'])}</code></li>"
            )
        callers = [x for x in c["callers"] if not is_test(x["file"])]
        if callers:
            parts.append("<li>Possible callers:<ul>")
            for x in callers:
                hop = x.get("hop", 1)
                conf_lvl = x.get("confidence_level", "high" if x["confidence"] == "exact" else "low")
                trace = ""
                if hop > 1 and x.get("path"):
                    trace = f" — path: <code>{esc(' -> '.join(x['path']))}</code>"
                parts.append(
                    f"<li>[hop {esc(hop)}] <code>{esc(x['file'])}:{esc(x['line'])}</code> "
                    f"in <code>{esc(x['in'])}</code> ({esc(x['confidence'])} / {esc(conf_lvl)}){trace}</li>"
                )
            parts.append("</ul></li>")
        else:
            parts.append("<li>No direct or indirect callers found</li>")
        if c["tests"]:
            items = ", ".join(f"<code>{esc(t)}</code>" for t in c["tests"])
            parts.append(f"<li>Related tests: {items}</li>")
        elif not is_test(c["file"]):
            parts.append("<li><strong>No related tests found</strong></li>")
        if c.get("pytest_command"):
            parts.append(f"<li>Suggested command: <code>{esc(c['pytest_command'])}</code></li>")
        parts.append("</ul>")
        parts.append("</section>")
    if warnings:
        parts.append('<section class="card warnings">')
        parts.append("<h2>Warnings</h2><ul>")
        parts.extend(f"<li>{esc(w)}</li>" for w in warnings)
        parts.append("</ul></section>")
    parts.append(
        "<footer>Matched by name and URL with import-aware resolution. "
        "Dynamic calls can be missed; related tests are not coverage; check before relying on it.</footer>"
    )
    parts.append("</body></html>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------

def should_fail(changes, threshold):
    if not threshold:
        return False
    min_rank = RISK_RANK[threshold]
    return any(RISK_RANK.get(c.get("risk", {}).get("level", "low"), 1) >= min_rank for c in changes)


def main():
    parser = argparse.ArgumentParser(description="Preview the impact of Python changes.")
    parser.add_argument("--repo", default=".", help="path to the Git repository")
    parser.add_argument("--base", default="HEAD", help="compare against this branch or commit")
    parser.add_argument("--output", help="save the report to a Markdown file")
    parser.add_argument("--html", help="save a self-contained report to an HTML file")
    parser.add_argument("--json", action="store_true", help="print the report as JSON (without AST objects)")
    parser.add_argument("--max-depth", type=int, default=None,
                        help="maximum caller traversal depth (default: 2 or .impactrc.json max_depth)")
    parser.add_argument("--fail-on", choices=("low", "medium", "high"),
                        help="exit with code 1 if any changed symbol meets or exceeds this risk level")
    args = parser.parse_args()
    if args.max_depth is not None and args.max_depth < 1:
        sys.exit("Error: --max-depth must be >= 1")
    try:
        changes, warnings = analyse(Path(args.repo), args.base, max_depth=args.max_depth)
        status_stream = sys.stderr if args.json else sys.stdout
        if args.output:
            Path(args.output).write_text(report(changes, warnings) + "\n", encoding="utf-8")
            print(f"Saved {args.output}", file=status_stream)
        if args.html:
            Path(args.html).write_text(html_report(changes, warnings) + "\n", encoding="utf-8")
            print(f"Saved {args.html}", file=status_stream)
        if args.json:
            print(json.dumps(json_report(changes, warnings), indent=2))
        elif not args.output and not args.html:
            print(report(changes, warnings))
    except (RuntimeError, OSError) as error:
        sys.exit(f"Error: {error}")

    if should_fail(changes, args.fail_on):
        sys.exit(1)


if __name__ == "__main__":
    main()
