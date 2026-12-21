# Feature Proposal 2: Guided Repo Onboarding

> **Status note:** This is a **proposal** only. Unverified claims about Code0 (CodeZero)'s current features or UI are marked as **assumptions**.
>
> **Overlap check (unverified — hands-on Code0 exploration was not completed):** Code0 may already handle parts of onboarding through chat Q&A and its *Functions* view (referenced in `PIPELINE.md`). Whether it provides a repeatable, 5-step static checklist with clickable file/line links and verification toggles is unverified.

## Problem
When a developer opens an unfamiliar repository, finding out *where things start*, how requests flow, and where tests live usually takes several ad-hoc searches or chat prompts. Answers can vary in structure from one prompt to the next, making it easy to miss key files (such as database migrations, auth helpers, or frontend API clients).

## Target Users
- New team members onboarding onto an existing repository.
- Developers evaluating an open-source template (such as `fastapi/full-stack-fastapi-template`).
- Reviewers or contractors who need a quick, trustworthy map before making their first change.

## Solution
Add a **Guided Repo Onboarding** checklist and interactive map inside Code0 *(proposal)* that walks developers through five repeatable stops in any project:
1. **Repository layout & entry points** (backend start file, frontend start file, config).
2. **Core data models & migrations** (schemas, ORM models, migration folder).
3. **One sample request path** (e.g., creating an item from route handler to CRUD helper to database).
4. **Test layout & helpers** (where tests live, shared fixtures/utils, how to run them).
5. **Conventions & quick links** (README, lint/format commands, environment setup).

Each stop links directly to real files and line numbers, and clearly separates **verified static findings** (from files on disk) from **AI-generated explanations** *(assumption: Code0 supports hybrid static + AI views)*.

## Workflow
1. Developer opens a repo in VS Code and selects **Start Guided Onboarding**.
2. Code0 runs a lightweight local scan (folders, manifest files, routes, tests) without running repo code.
3. A 5-step side panel opens with clickable file links and a progress checklist ("Mark verified").
4. Developer clicks into each stop, optionally asks a follow-up question scoped to that stop, and opens the real files to confirm.
5. Developer exports the completed map as Markdown for personal notes or team docs.

## Benefits
- **Consistent onboarding:** Every developer gets the same structured checklist instead of guessing good prompts.
- **Faster first change:** Developers locate entry points, routes, models, and tests in minutes.
- **Lower hallucination risk:** File-backed stops anchor explanations to real paths and lines.
- **Reusable across teams:** Exported Markdown stays useful outside the editor.

## Technical Considerations and Dependencies
- **Dependencies:**
  - Read access to workspace files and basic framework detectors (e.g., FastAPI, Django, Flask, React/Vite, `pyproject.toml`, `package.json`).
  - VS Code tree view or webview panel *(assumption — verify Code0's panel architecture)*.
  - Optional reuse of Code0's existing repository indexing or Functions view *(assumption — unverified because hands-on Code0 exploration was not completed)*.
- **Considerations:**
  - Must never execute project code or install packages during onboarding.
  - Large monorepos need folder-skip rules (e.g., `.git`, `node_modules`, `.venv`, `__pycache__`) and pagination.
  - Should gracefully show *"Not detected"* instead of guessing when a framework pattern is unfamiliar.
  - Must clearly label AI-written summaries versus deterministic file lookups.
