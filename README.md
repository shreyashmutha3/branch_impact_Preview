# Branch Impact Preview

Local-first static change impact analysis for Python Git repositories. See which functions, methods, class fields, and module-level constants changed, who may call or reference them (directly and transitively), which API routes are affected, which tests look related, and a ready-to-run `pytest` command.

**Standard library Python (3.10+) and Git only.** No third-party packages, no AI models, no network calls, and the analysed repository's code is never executed.  
Use Python 3.14 for `fastapi/full-stack-fastapi-template`, which uses newer syntax older versions cannot parse.

## Quick start

```powershell
# Markdown report to stdout (compares working tree vs HEAD)
python impact.py --repo path/to/repo

# Compare against a branch and save Markdown or self-contained HTML
python impact.py --repo path/to/repo --base main --output report.md
python impact.py --repo path/to/repo --base main --html report.html

# Machine-readable JSON output (no AST objects)
python impact.py --repo path/to/repo --base main --json

# Deeper multi-hop analysis (default: 2) and CI gating
python impact.py --repo path/to/repo --base main --max-depth 3 --fail-on high
```

## CLI flags

| Flag | Default | Description |
|---|---|---|
| `--repo PATH` | `.` | Path to the target Git repository |
| `--base REF` | `HEAD` | Compare working tree against this branch or commit (uses `git merge-base` when not `HEAD`) |
| `--output PATH` | — | Save Markdown report to a file |
| `--html PATH` | — | Save a single self-contained HTML report (inline CSS, escaped text, no external links) |
| `--json` | off | Print structured JSON report to stdout (status messages go to stderr) |
| `--max-depth N` | `2` (or `.impactrc.json`) | Maximum caller traversal depth (prevents cycles; records hop distance and call path) |
| `--fail-on {low,medium,high}` | — | Exit with code `1` if any changed symbol meets or exceeds this risk level |

## Confidence labels & risk rules

**Call resolution (import-aware AST analysis):**
- `exact` (`high` confidence): call or reference resolves to the target via same-file scope or parsed imports (`import x`, `import x as y`, `from x import y as z`, relative imports, module-qualified calls).
- `name-only` (`low` confidence): bare symbol name matches, but import/module resolution could not confirm it.

**Risk levels:**
- `high`: matches a configured `critical_routes` prefix, **or** has non-test callers / API route with no related tests found.
- `medium`: has non-test callers / API route, with related tests found *(not coverage)*.
- `low`: otherwise.

## Project configuration (`.impactrc.json`)

Place an optional `.impactrc.json` in the target repository root:

```json
{
  "ignore_paths": ["**/migrations/**", "generated_*.py"],
  "critical_routes": ["/auth", "/payments", "/api/v1/login"],
  "max_depth": 2
}
```

| Field | Type | Description |
|---|---|---|
| `ignore_paths` | `string[]` | Glob patterns excluded from change detection and repo scanning |
| `critical_routes` | `string[]` | URL prefixes that automatically mark affected symbols `high` risk with a critical-route reason |
| `max_depth` | `integer >= 1` | Default caller traversal depth (overridden by `--max-depth`) |

Invalid JSON or field types produce a warning in the report and fall back safely to defaults.

## CI / GitHub Actions example

```yaml
name: Branch Impact Preview
on:
  pull_request:
    branches: [main]

jobs:
  impact:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.14"
      - name: Run impact analysis
        run: python impact.py --repo . --base origin/main --html impact-report.html --fail-on high
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: impact-report
          path: impact-report.html
```

## Run tests

```powershell
# Root CLI tests
python -m unittest -v

# Optional companion web app backend tests
cd webapp
.\.venv\Scripts\python.exe -m unittest -v tests/test_api.py
```

## Honest limitations

- **Python only.** Frontend TypeScript/JavaScript, SQL, templates, and config files are not analysed.
- **Static heuristics are not proof.** Dynamic calls (`getattr`, registries, callbacks, dependency injection) can be missed, and `name-only` matches can be false positives.
- **Bounded traversal.** Multi-hop caller tracing stops at `--max-depth` (default `2`).
- **"Related tests" is not coverage.** It means a test file calls the symbol (directly or via a helper within `--max-depth`) or requests its HTTP route URL.
- **Comment-only edits.** Touching a comment or whitespace inside a function/constant span still marks that symbol as modified.
- **Module-level scope.** Constants are detected for top-level `UPPER_CASE` names only; arbitrary dynamic module state mutations are not tracked.
- **Nested router prefixes.** `APIRouter(prefix=...)` defined in the same file is detected; prefixes added later via `app.include_router(..., prefix=...)` in another file are not combined automatically.
