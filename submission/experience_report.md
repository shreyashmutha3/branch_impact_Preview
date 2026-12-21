# Product Experience Report: Code0 (CodeZero) & Branch Impact Preview Prototype

**Author:** Shreyash Anand Mutha  
**Repository explored:** https://github.com/fastapi/full-stack-fastapi-template  
**Local clone used for prototype verification:** `..\full-stack-fastapi-template`  
**Status note:** Both the CLI (`impact.py`) and web app (`webapp/`) are **prototypes**, not production software.

## 1. Repository Explored
- **Repository link:** https://github.com/fastapi/full-stack-fastapi-template
- **Why this repo:** It is a realistic full-stack web application (FastAPI Python backend, React/TypeScript frontend, pytest backend tests, Playwright frontend tests) with routers, CRUD helpers, and test utilities. It also uses modern Python syntax that required Python 3.14 for `ast.parse`.

## 2. Hands-On Exploration of Code0 (CodeZero)
I **did not complete** the hands-on Code0 (CodeZero) VS Code extension exploration tasks before preparing this submission:
- **Setup, usability, and first impression in VS Code:** Not completed — no observations recorded.
- **(a) Project structure in Code0:** Not completed in Code0 (no answer or screenshot captured).
- **(b) Callers of `get_user_by_email` in Code0:** Not completed in Code0 (no answer or screenshot captured).
- **(c) Tests using `crud.create_item` in Code0:** Not completed in Code0 (no answer or screenshot captured).
- **Additional planned tasks (trace creating an item, plan adding a `priority` field):** Not completed in Code0.
- **Screenshots:** None captured.

No Code0 answers, observations, or screenshots have been invented. Any statements in this submission about current Code0 features (such as *Functions* view, *Planned mode*, citations, network requirements, or graph extensibility) are marked explicitly as **assumptions** to verify in the extension.

## 3. Prototype Built & Real Verification (`impact.py` + `webapp/`)
To demonstrate my product idea concretely, I built **Branch Impact Preview** as a local **prototype**:

### CLI Prototype (`impact.py` — standard library + Git only)
- **Tools verified:** Python `3.14.11` and Git `2.56.1.2`.
- **Unit tests (`python -m unittest -v`):** **7/7 passed** (`OK`, `4.040s`).
- **Test edit on `fastapi/full-stack-fastapi-template`:** I added **only a comment** (`# preview impact`) at the end of `return session_user` inside `get_user_by_email` in `backend/app/crud.py`. Even though runtime behavior did not change, the prototype still marked `get_user_by_email` as **`modified`** because it compares changed line ranges rather than normalized ASTs.
- **Real output from `report.html` (0 parse warnings under Python 3.14):**
  - **Changed functions:** `1` (`Added: 0`, `Modified: 1`, `Removed: 0`)
  - **`get_user_by_email` (`modified`) in `backend/app/crud.py`**
  - **Possible non-test callers (8, all labelled `likely`):**
    - `backend/app/api/routes/login.py:58` in `recover_password`
    - `backend/app/api/routes/login.py:85` in `reset_password`
    - `backend/app/api/routes/login.py:109` in `recover_password_html_content`
    - `backend/app/api/routes/users.py:61` in `create_user`
    - `backend/app/api/routes/users.py:151` in `register_user`
    - `backend/app/api/routes/users.py:90` in `update_user_me`
    - `backend/app/api/routes/users.py:204` in `update_user`
    - `backend/app/crud.py:46` in `authenticate`
  - **Related tests (5 matches):**
    - `backend/tests/api/routes/test_users.py:112`, `:496`, `:55`, `:74`
    - `backend/tests/utils/user.py:39` *(helper file under `tests/`, not a test function itself)*

### Companion Web App Prototype (`webapp/` — FastAPI + React/Vite)
- Reuses `impact.py` without rewriting it; adds Stage 2 deterministic risk rules (`High` / `Medium` / `Low` + reason), REST API on `127.0.0.1` (`GET /api/health`, `GET /api/impact`, `POST /api/explain`), optional OpenAI-compatible LLM explanation with user consent (keeps key in `webapp/.env`, never included in submission), and a dark-theme React dashboard with inline SVG impact map.
- **Backend unit tests (`tests/test_api.py`):** **10/10 passed** (`OK`, `3.462s`, LLM mocked).
- **Frontend build (`npm.cmd run build`):** Built cleanly with `tsc && vite build` (`602ms`, 0 vulnerabilities reported).
- **Live HTTP probe:** Verified `GET /api/health` (`200`), `GET /api/impact` through Vite proxy (`200`, `get_user_by_email` rated **`Medium`** — *"Has 8 non-test callers, with 5 related tests found (not coverage)."*), `?repo=...` rejected (`400`), `POST /api/explain` without key (`503`), and both `/` pages (`200`).
- **Not verified yet:** Live LLM API call (no API key configured) and visual inspection of the rendered UI layout in a browser.

## 4. Known Limits of the Prototype
- **Python only** (frontend TypeScript/JavaScript, SQL, migrations, and config are not analysed).
- **Name-based caller matching:** Dynamic calls, aliases, and callbacks can be missed, and same-named functions can be wrongly flagged.
- **Direct callers only:** Indirect callers through helpers (such as `tests/utils/user.py` or `tests/utils/item.py:create_random_item`) are not traced yet.
- **"Related tests" is not coverage:** It means a test file calls the function or hits its URL.
- **Comment-only edits mark a function `modified`** (confirmed during the test run on `get_user_by_email`).
- **Module-level changes** (constants, class fields) are not reported.
- **Prototype only**, not production software.
