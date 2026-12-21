# Code0 (CodeZero) Usage Reflection

**Author:** Shreyash Anand Mutha  
**Repository explored:** https://github.com/fastapi/full-stack-fastapi-template

> **Honest status note:** I **did not complete** hands-on exploration of the Code0 (CodeZero) VS Code extension before preparing this submission. No Code0 answers, observations, or screenshots are included or fabricated below.

---

## Planned Code0 Tasks (Not Completed)

| # | Task | Goal | Code0 Status | What I checked in Code0 | Screenshot |
|---|---|---|---|---|---|
| (a) | Project structure | Explain repository layout and where the backend starts | Not completed | None (not run in Code0) | None |
| (b) | Callers of `get_user_by_email` | Find everything calling `get_user_by_email` before editing it | Not completed | None (not run in Code0) | None |
| (c) | Tests using `crud.create_item` | Find direct and indirect tests using `crud.create_item` | Not completed | None (not run in Code0) | None |

---

## What *Was* Verified Locally (Outside Code0)

To ground the product proposal in real evidence rather than guesswork, I inspected `fastapi/full-stack-fastapi-template` directly and ran the **Branch Impact Preview prototype**:

1. **Project structure check (independent repo inspection, not Code0):** Confirmed top-level folders including `backend/` (`app/main.py`, `app/models.py`, `app/crud.py`, `app/api/`, `tests/`), `frontend/` (React/TypeScript/Vite + Playwright tests), `packages/react-email/`, `scripts/`, and `.github/workflows/`.
2. **`get_user_by_email` impact check (prototype `impact.py` + `webapp/` API + direct repo search):** Adding only a comment (`# preview impact`) inside `backend/app/crud.py:37` caused the prototype to mark `get_user_by_email` as `modified` and find **8 likely non-test callers** (`crud.py:46`, `login.py:58/85/109`, `users.py:61/90/151/204`) plus **5 test/utility matches** (`test_users.py:55/74/112/496` and helper `tests/utils/user.py:39`), rated **Medium risk** in `webapp/`. Zero matches in `frontend/src/`.
3. **`crud.create_item` test check (independent repo inspection, not Code0):** Confirmed `crud.create_item` (`backend/app/crud.py:63`) is distinct from route handler `create_item` (`backend/app/api/routes/items.py:62`). In `backend/tests/`, only `backend/tests/utils/item.py:16` (`create_random_item`) calls `crud.create_item` directly, while **7 test functions** in `backend/tests/api/routes/test_items.py` invoke `create_random_item` (8 calls total: lines `30, 58, 71, 72, 85, 117, 132, 157`).

---

## Reflection
- **What this gap means:** Without completing the live Code0 session, I cannot make factual claims about Code0's exact UI wording, latency, or accuracy on these three tasks. Those remain open to verify before any production roadmap commitment.
- **How the prototype still adds value:** Building and running `impact.py` and `webapp/` exposed concrete engineering trade-offs — comment-only edits flagged as modified, bare name-matching collisions, and test helpers hiding indirect callers — which directly shape the Branch Impact Preview PRD and future roadmap.
