# Feature Proposal 3: Evidence-Linked Answers

> **Status note:** This is a **proposal** only. Unverified claims about Code0 (CodeZero)'s current citation behaviour are marked as **assumptions**.
>
> **Overlap check (unverified — hands-on Code0 exploration was not completed):** Code0 may already show file names or links in chat or its *Functions* view *(assumption — not yet verified in Code0)*. Whether it validates quoted snippets against disk, tags match methods (`AST` vs. `Text Search` vs. `AI`), and downgrades unverified claims is unverified.

## Problem
When an AI coding assistant explains code, lists callers, or suggests a plan, developers still have to verify every claim before trusting it. If an answer lacks exact file paths, line numbers, matched snippets, or a confidence note, developers waste time hunting through search results — or worse, trust an inaccurate answer. *(Current Code0 citation behaviour was not observed because hands-on Code0 exploration was not completed.)*

## Target Users
- Developers checking change impact (e.g., *"What calls `get_user_by_email`?"*).
- Developers finding tests before refactoring (e.g., *"Which tests use `crud.create_item`?"*).
- Tech leads and reviewers auditing AI-generated plans or explanations.

## Solution
Require every factual claim about repository code in Code0 answers to attach **verifiable evidence** *(proposal)*:
- **Clickable `file:line` badge** that jumps straight to the line in VS Code.
- **Short exact snippet** quoted from disk at answer time.
- **Source tag** showing how the claim was found: `AST / Symbol Match`, `Text Search`, `Git Diff`, or `AI Summary (verify)`.
- **Confidence badge** (e.g., `confirmed`, `likely`, `name match only`, `not found`).
- **Missing/checked summary** listing what the tool did *not* search (e.g., frontend files, dynamic imports, external packages).
- **One-click "Verify with search"** button to cross-check any claim in VS Code's built-in search.

## Workflow
1. Developer asks a question in Code0 (e.g., *"What calls `get_user_by_email`?"*).
2. Code0 gathers candidate matches from static tools/search alongside its explanation.
3. The answer renders each claim with clickable `file:line` links, exact snippets, source tags, and confidence labels.
4. Any claim without a matching snippet on disk is automatically downgraded to `unverified` and flagged.
5. Developer clicks citations to inspect the real code, optionally marks them checked, and copies the evidence list into a PR or review note.

## Benefits
- **Faster verification:** One click opens the exact line instead of re-typing searches.
- **Higher trust and fewer silent mistakes:** Unverified claims stand out visibly instead of blending in with real references.
- **Better learning:** Developers see *how* the tool reached its conclusion (AST vs. text search vs. inference).
- **Auditability:** Evidence blocks can be saved into review notes or design docs.

## Technical Considerations and Dependencies
- **Dependencies:**
  - Post-processing validator that checks every cited `path:line` exists on disk and matches the quoted snippet.
  - VS Code editor navigation API (`openTextDocument` + line highlight) *(assumption — verify Code0's extension hooks)*.
  - Integration with VS Code workspace search or language-server references (`vscode.executeReferenceProvider`) where available.
- **Considerations:**
  - File contents change quickly; citations should show a stale warning if the file was edited after the answer was generated.
  - Must escape snippets before rendering in webviews to avoid HTML/script injection.
  - Should avoid showing fabricated line numbers: if a line cannot be verified, omit the number and label it `unverified`.
  - Large result sets should group matches by folder (e.g., `app/` vs. `tests/`) and cap initial display with a *"Show all"* toggle.
