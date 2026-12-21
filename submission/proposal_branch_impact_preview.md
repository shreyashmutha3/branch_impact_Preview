# Feature Proposal 1: Branch Impact Preview

> **Status note:** A standalone CLI **prototype** (`impact.py`) and companion web app **prototype** (`webapp/`, FastAPI + React/Vite) exist in this workspace for Python + Git repositories. The full Code0 (CodeZero) VS Code extension integration described here is a **proposal**, not a built feature. Unverified details about Code0's internals are marked as **assumptions**.
>
> **Overlap check (unverified — hands-on Code0 exploration was not completed):** Code0's *Functions* view (referenced in `PIPELINE.md`) may already help trace some call relationships interactively. Whether Code0 already offers a diff-based, local-only, pre-push impact report is unverified. In our prototype test on `fastapi/full-stack-fastapi-template`, editing **only a comment** inside `get_user_by_email` still marked the function as `modified`.

## Problem
Before pushing a branch or opening a pull request, developers often ask: *"Which parts of the codebase could this change break, and which tests should I run?"* Today, answering this manually requires running `git diff`, searching for every changed function name, checking API routes, and guessing related tests.

## Target Users
- Developers preparing a commit or pull request on a Python or full-stack repo.
- Reviewers who want a quick map of touched functions, callers, routes, and related tests.
- Engineers working in privacy-sensitive or offline environments who still want fast local checks.

## Solution
Add a local **Branch Impact Preview** panel inside the Code0 VS Code extension *(proposal)*. It compares the working tree or current branch against a base branch (default `HEAD` or `main`), parses changed Python files without executing them, and shows:
- Added, modified, and removed functions.
- Candidate direct callers with **confidence labels** (`likely` vs. `name match only`).
- Detected API routes (e.g., FastAPI `APIRouter` methods and prefixes).
- Related tests (direct calls or URL matches), clearly noted as *not* true coverage.
- A clear **limits note** warning that dynamic calls, aliases, and callbacks can be missed.
- *(Planned follow-up from Stage 2 — not yet built in prototype)*: High / Medium / Low risk labels with plain-English reasons.

## Workflow
1. Developer edits code on a branch (or leaves changes uncommitted).
2. Developer clicks **Preview Branch Impact** in Code0 (or runs the CLI).
3. The analyser runs `git diff` and parses relevant files with an AST parser (never executing repo code).
4. Results appear grouped by changed function, with clickable file/line links, confidence labels, and export buttons (Markdown or self-contained HTML).
5. Developer inspects `likely` callers, checks flagged gaps (e.g., functions with no related tests), runs relevant tests, and pushes with more confidence.

## Benefits
- **Faster pre-push checks:** One view replaces repeated manual searches.
- **Honest results:** Confidence labels and limits prevent false confidence.
- **Zero AI cost for the core check:** Runs locally using Git + AST parsing, with optional AI follow-up only if the user asks.
- **Safer reviews:** Exported Markdown/HTML summaries can be pasted into PR descriptions.

## Technical Considerations and Dependencies
- **Prototype limits to address before production:**
  - Python only (does not analyse TypeScript/JavaScript or other languages yet).
  - Callers are matched by name (false positives for same-named functions; missed dynamic calls, callbacks, and aliases).
  - Direct callers only (no multi-hop call graph yet).
  - "Related tests" means a call or URL match, not line/branch coverage.
  - Module-level changes (constants, class fields, config) are not reported.
  - Python version matters: `fastapi/full-stack-fastapi-template` uses newer syntax requiring Python 3.14 for `ast.parse`.
- **Dependencies:**
  - Git available on `PATH` inside the VS Code environment.
  - Python 3.10+ (3.14 for newer syntax) for the prototype script, or VS Code language server / tree-sitter integration for a multi-language extension version.
  - VS Code Webview API *(assumption — verify Code0's UI architecture)* with strict HTML escaping (XSS prevention) and no external scripts or network calls.
  - *(Optional future dependency)* Existing Code0 index or graph view *(assumption — unverified because hands-on Code0 exploration was not completed)*.
