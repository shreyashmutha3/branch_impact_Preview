# Branch Impact Preview Web App (Prototype)

A local FastAPI + React (Vite) web app built inside `webapp/` that **reuses `../impact.py` without modifying it** and adds:
- Stage 2 deterministic risk rules (`High` / `Medium` / `Low`) with plain-English reasons.
- Local REST API listening on `127.0.0.1` only (`GET /api/health`, `GET /api/impact`, `POST /api/explain`).
- Optional OpenAI-compatible LLM explanation endpoint (`POST /api/explain`) that sends **only** the selected function and its direct non-test callers, requires explicit user confirmation before sending, labels output `"AI suggestion, verify it"`, and **never** alters risk labels.
- Dark-theme responsive React dashboard with risk summary cards, search, filters, function list, details panel, inline SVG impact map, and loading/empty/error states.

Existing project files (`impact.py`, `test_impact.py`, `README.md`, `PIPELINE.md`, etc.) and `submission/` are untouched.

## Windows Setup (PowerShell)

### 1. Backend setup
```powershell
cd "c:\Branch Impact Preview\webapp"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item .env.example .env
```

Edit `webapp\.env` and set `REPO_PATH` (for example `..\..\full-stack-fastapi-template`, resolved relative to `webapp\`, or an absolute path like `C:\full-stack-fastapi-template`).
Leave `LLM_API_KEY` empty to run purely locally with zero network calls. Never commit `.env` (it is ignored by `.gitignore`).

### 2. Frontend setup
```powershell
cd "c:\Branch Impact Preview\webapp\frontend"
npm.cmd install
```
*(If PowerShell allows script execution on your machine, `npm` works identically to `npm.cmd`.)*

## Run Tests

Backend tests (risk rules, endpoints, `REPO_PATH` isolation, consent guard, and mocked LLM):
```powershell
cd "c:\Branch Impact Preview\webapp"
.\.venv\Scripts\python.exe -m unittest -v tests/test_api.py
```

Root prototype tests (unchanged):
```powershell
cd "c:\Branch Impact Preview"
python -m unittest -v
```

## Build & Run

### Option A: Production build served by FastAPI on `http://127.0.0.1:8000`
```powershell
cd "c:\Branch Impact Preview\webapp\frontend"
npm.cmd run build

cd "c:\Branch Impact Preview\webapp"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Then open `http://127.0.0.1:8000`.

### Option B: Development servers (backend + Vite hot reload)
Terminal 1 (backend):
```powershell
cd "c:\Branch Impact Preview\webapp"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Terminal 2 (frontend):
```powershell
cd "c:\Branch Impact Preview\webapp\frontend"
npm.cmd run dev
```
Then open `http://127.0.0.1:5173`. Vite proxies `/api` requests to `http://127.0.0.1:8000`.

## API Summary
- `GET /api/health` — returns status, repo configuration flags, and `llm_configured` (never leaks `LLM_API_KEY`).
- `GET /api/impact` — runs `impact.analyse()` against `REPO_PATH` (never accepts a repository path from the request; passing `?repo=...` returns HTTP 400).
- `POST /api/explain` — JSON body `{ "function_id": "<id>", "confirm_send": true }`. Sends only that function's code and its direct non-test caller lines to `LLM_BASE_URL/chat/completions`. Returns HTTP 503 if no LLM key is configured.

## Limits (inherited from `impact.py` prototype)
- Python only; frontend TypeScript/JavaScript is not analysed.
- Callers are matched by name: dynamic calls, aliases, and callbacks can be missed, and same-named functions can be wrongly flagged.
- Direct callers only (no multi-hop call graph).
- "Related tests" means a test file calls the function or its URL — not coverage.
- Comment-only edits inside a function still mark that function as `modified`.
- Module-level changes (constants, class fields) are not reported.
- Prototype only, not production software.
