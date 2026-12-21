# PRD: Branch Impact Preview

> **Status:** Draft PRD for a proposed Code0 (CodeZero) VS Code extension feature. **Branch Impact Preview is a prototype**, not production software. A standalone Python + Git prototype (`impact.py`) already exists for Stage 1 (Markdown + self-contained HTML report). Risk labels (Stage 2) and VS Code integration are **not yet built**. During our test run on `fastapi/full-stack-fastapi-template`, the test edit was **only a comment** (`# preview impact` inside `get_user_by_email`), yet the prototype still marked the function as `modified` because it compares changed line ranges rather than AST semantics. Unchecked claims about Code0's current architecture are marked as **assumptions**. All numbers marked *(target)* are proposed targets, not measured results.

---

## 1. Problem Statement
Before committing or pushing code, developers need a quick, trustworthy answer to:
1. Which functions did I actually change?
2. Which other code and API routes might be affected?
3. Which tests look related — and where do I have no related test match?

Doing this by hand requires switching between `git diff`, editor search, and test folders. Using an AI chat alone can feel slow, cost tokens, or mix verified references with guesses.

## 2. Objectives
- Give developers a fast, local-only pre-push preview of changed Python functions, direct callers, API routes, and related tests.
- Keep output honest: show confidence labels (`likely` vs. `name match only`), source limits, and parse warnings instead of presenting guesses as proof.
- Produce output that works both inside a terminal/browser today (prototype) and inside VS Code later (Code0 proposal).

**Non-goals (for v1):**
- Executing the analysed repository's code or running its test suite.
- Replacing real code coverage tools, type checkers, or full PR review.
- Full multi-language semantic analysis in the initial MVP (Python first).

## 3. Personas
1. **Priya — Backend / Full-Stack Developer**
   - Works daily in a FastAPI/Python repo like `fastapi/full-stack-fastapi-template`.
   - Wants a 5-second sanity check before pushing a branch so she doesn't miss callers or tests.
2. **Arjun — Code Reviewer / Tech Lead**
   - Reviews multiple pull requests per week.
   - Wants an attached, scannable HTML or Markdown summary showing changed functions, affected routes, and gaps to inspect.
3. **Maya — Privacy-Sensitive / Offline Engineer**
   - Works in environments where sending source code to external AI APIs is restricted or undesirable.
   - Needs local-only static analysis with zero API keys or network calls.

## 4. User Stories
- As a **developer**, I want to run a single command (or click one button in Code0) against my uncommitted changes or a base branch (`main`) so I see every added, modified, and removed Python function.
- As a **developer**, I want each possible caller labelled with its confidence (`likely` or `name match only`) so I know which ones to check first.
- As a **developer**, I want API route changes matched against test URL calls (e.g., `client.post(...)`) so I spot tests that hit routes indirectly.
- As a **reviewer**, I want a single self-contained HTML report with escaped text so I can open it safely offline or share it without external links.
- As a **developer**, I want a High / Medium / Low risk label with a plain-English reason *(planned Stage 2)* so I focus first on untested changes with callers or routes.
- As a **user**, I want parse warnings and limits shown clearly so I am never misled by a partial scan.

## 5. Functional Requirements

| ID | Requirement | Status |
|---|---|---|
| FR-1 | Compare working tree against `HEAD` by default, or against `--base <branch/commit>` using `git merge-base`. | Built (prototype) |
| FR-2 | Detect added, modified, and removed Python functions and methods (including untracked `.py` files) without executing repo code. | Built (prototype) |
| FR-3 | Find direct callers across the repo (skipping `.git`, `.venv`, `venv`, `node_modules`, `__pycache__`, `site-packages`) and label each `likely` or `name match only`. | Built (prototype) |
| FR-4 | Detect FastAPI-style `APIRouter` route decorators and prefixes (`get`, `post`, `put`, `patch`, `delete`). | Built (prototype) |
| FR-5 | Identify related tests by direct function call or HTTP URL pattern match, clearly marked as *not* coverage. | Built (prototype) |
| FR-6 | Output Markdown to stdout (default) or `--output PATH`. | Built (prototype) |
| FR-7 | Output one self-contained HTML report with `--html PATH`, including summary counts, one section per changed function, escaped text, inline CSS, and no external links. | Built (prototype) |
| FR-8 | Surface parse errors/warnings and a limits footer in every report. | Built (prototype) |
| FR-9 | Add risk labels (`High` / `Medium` / `Low`) with a reason per function. | Planned (Stage 2) |
| FR-10 | Add `--json` output (without AST objects) for editor/CI integration. | Planned |
| FR-11 | Show clickable `file:line` links in a Code0 VS Code panel *(assumption: Code0 supports custom webview/tree panels)*. | Proposed |
| FR-12 | Ignore comment-only or whitespace-only edits inside a function body (optional toggle). | Future |

## 6. Non-Functional Requirements
- **Privacy & Security:** Local-only execution; never send code over the network; never execute analysed code; escape all repo-derived text in HTML (`html.escape(..., quote=True)`) to prevent XSS.
- **Dependencies:** Prototype uses Python standard library + Git only (no third-party packages or API keys).
- **Compatibility:** Python 3.10+ (Python 3.14 recommended for repos with newer syntax like `fastapi/full-stack-fastapi-template`). Works on Windows, macOS, and Linux where Git is on `PATH`.
- **Reliability:** Unparseable files produce a warning and are skipped without crashing the full scan.
- **Performance *(target)*:** Complete a scan of a medium repo (200–500 Python files) in under 3 seconds locally *(target — not yet benchmarked)*.
- **Honesty / Explainability:** Every report must include confidence labels and the prototype limits note.

## 7. User Journey
1. **Trigger:** Developer finishes editing a Python file (e.g., `get_user_by_email` in `backend/app/crud.py`) and prepares to commit or push.
2. **Run:** Developer runs `python impact.py --repo . --html report.html` (or clicks **Preview Branch Impact** in Code0 in the proposed version).
3. **Scan:** Tool reads Git diff, parses Python files via `ast`, finds callers/routes/tests, and writes the report locally.
4. **Review:** Developer opens `report.html`, checks summary counts (`Added / Modified / Removed`), scans `likely` callers, and notes related test files.
5. **Verify:** Developer opens key callers (and any missing test cases) in VS Code, runs the relevant tests, and fixes gaps before pushing.
6. **Share (optional):** Developer attaches the Markdown or HTML summary to the pull request.

## 8. Workflow Diagram

```mermaid
flowchart LR
    A[Git diff vs HEAD or base] --> B[Change detector]
    C[Repo Python files] --> D[AST parser]
    B --> E[Impact analyser]
    D --> E
    E --> F[Callers, routes, related tests]
    F --> G[Risk rules - Stage 2 planned]
    G --> H[Markdown / HTML report]
    H -. proposed .-> I[Code0 VS Code Impact View]
```

## 9. Wireframes (Low-Fidelity Text Mockups)

### A. CLI / Self-Contained HTML Report (Prototype — Built)
```text
+-----------------------------------------------------------------------+
| Branch Impact Preview                                                 |
| [Changed functions: 1]  [Added: 0]  [Modified: 1]  [Removed: 0]       |
+-----------------------------------------------------------------------+
| get_user_by_email (modified) in backend/app/crud.py                   |
| - Possible callers:                                                   |
|   - backend/app/api/routes/login.py:58 in recover_password (likely)   |
|   - backend/app/api/routes/users.py:61 in create_user (likely)        |
|   - ...                                                               |
| - Related tests: backend/tests/api/routes/test_users.py:55, ...       |
+-----------------------------------------------------------------------+
| Footer: Matched by name and URL. Dynamic calls can be missed; check   |
| before relying on it.                                                 |
+-----------------------------------------------------------------------+
```

### B. Proposed Code0 VS Code Side Panel (Proposal — Not Built)
```text
+----------------------------------+
| CODE0: BRANCH IMPACT    [Base v] |
| [Refresh]  [Export MD] [HTML]    |
+----------------------------------+
| Summary: 1 changed | 0 warn      |
+----------------------------------+
| v get_user_by_email (modified)   |
|   Risk: [Medium - Stage 2]       |
|   Callers (8)                    |
|   > login.py:58  likely          |
|   > users.py:61  likely          |
|   > crud.py:46   likely          |
|   Related tests (5)              |
|   > test_users.py:55             |
|   > utils/user.py:39  (helper)   |
+----------------------------------+
| Limits: local name/URL matching. |
+----------------------------------+
```

## 10. Milestones & Future Roadmap
- **Milestone 0 — Core CLI (Built, prototype):** Git diff change detector, AST caller/route/test matcher, Markdown output, unit tests.
- **Milestone 1 — HTML Report (Built, prototype):** `--html PATH` self-contained report with summary counts, per-function cards, strict HTML escaping, and unit tests.
- **Milestone 2 — Risk Labels & JSON (Planned — not built):** High/Medium/Low risk label with plain-English reason in Markdown and HTML, plus `--json` output and tests for each level.
- **Milestone 3 — Accuracy & Code Review Fixes (Planned — not built):** Address strict review findings (comment-only edits, helper vs. test distinction, alias/import handling, better error handling).
- **Milestone 4 — Code0 Extension Integration (Proposal — not built):** Wrap results in a VS Code panel with clickable `file:line` jumps and optional multi-hop depth expansion.

### Future Features (not built)
- **Ignore comment-only changes *(not built)*:** Compare normalized ASTs instead of raw line spans so comment-only edits (such as `# preview impact` inside `get_user_by_email`) and whitespace-only tweaks do not flag a function as `modified`.
- **Show indirect callers *(not built)*:** Trace multi-hop caller chains (e.g., `crud.create_item` → `tests/utils/item.py:create_random_item` → 7 test functions in `test_items.py`) with configurable depth limits and cycle protection.
- **Suggest which tests to run *(not built)*:** Rank and output a ready-to-run test command (e.g., `pytest` file/node targets) distinguishing real test functions from helper modules under `tests/`, while still noting this is not true coverage.
- **Explain why each item is risky *(not built)*:** Attach a plain-English risk level (`High` / `Medium` / `Low`) plus the specific reason (e.g., *"has 8 non-test callers and an API route, no related tests found"*), aligned with Stage 2 rules.
- **Show the impact inside the Code0 graph *(not built)*:** Render changed functions, callers, API routes, and related tests directly inside Code0's graph view *(assumption: Code0 exposes an extensible graph view — verify in Code0)*.

## 11. Success Metrics *(all values are targets, not measured results)*
- **Pre-push adoption *(target)*:** Developers run the preview on at least 50% of feature branches in a pilot team.
- **Time saved *(target)*:** Cut manual caller/test lookup time from several minutes to under 30 seconds per branch change.
- **Precision on `likely` matches *(target)*:** At least 85% of `likely` callers are genuine references when manually sampled.
- **Safety / reliability *(target)*:** Zero crashes on unparseable files; 100% of dynamic strings escaped in HTML output.
- **User trust *(target)*:** Positive feedback that confidence labels and limits notes prevent false assumptions *(not yet measured — user testing has not been run)*.

## 12. Acceptance Criteria
**Current Prototype (Stage 1):**
- Running `python -m unittest -v` passes all unit tests (currently 7/7 passing).
- Running `python impact.py --repo <path> --html report.html` creates a single self-contained HTML file with no `http://` or `https://` links, summary counts (`Changed functions`, `Added`, `Modified`, `Removed`), one section per changed function, confidence labels, warnings when present, and the limits note.
- Untrusted characters (`<`, `>`, `&`, `"`, `'`) in names, files, routes, callers, tests, and warnings are HTML-escaped.
- Existing Markdown stdout and `--output PATH` behaviours remain unchanged.

**Future Risk Labels (Stage 2, not yet built):**
- Each changed function displays `High`, `Medium`, or `Low` with a clear reason matching the rules in [PIPELINE.md](../PIPELINE.md). *(Built in the `webapp/` prototype backend; CLI `impact.py` still awaits Stage 2.)*
- Unit tests cover all three risk levels and pass.

**Future VS Code Integration (Proposal):**
- Clicking any caller or test item opens the exact file and line in VS Code.
- Code0 clearly distinguishes deterministic AST/Git matches from AI-generated explanations.

---

## 13. Known Limits of the Prototype
- Python only (frontend TypeScript/JavaScript is not analysed).
- Name-based caller matching can produce false positives and miss dynamic calls, callbacks, and aliases.
- Direct callers only (no transitive call graph).
- "Related tests" means a call or URL match — not real test coverage.
- Module-level changes (constants, class fields, config) are ignored.
- Comment-only edits inside a function still mark that function as modified.
- Prototype only, not production software.
