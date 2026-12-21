# Code0 (CodeZero) Verification Notes

**Repository:** https://github.com/fastapi/full-stack-fastapi-template (`..\full-stack-fastapi-template`)

> **Important separation of sources:**
> - **My CodeZero results / my checks:** Still blank (`[TO FILL]`) because no CodeZero answers were pasted yet.
> - **Assistant's independent checks:** Verified directly against `..\full-stack-fastapi-template` on disk. These are **not** CodeZero outputs and **not** your manual checks.

---

## (a) Explain the project structure

### My CodeZero results *(to fill by you)*
- **CodeZero answer:** `[TO FILL]`
- **How it helped:** `[TO FILL]`
- **What I checked myself:** `[TO FILL]`
- **What was hard:** `[TO FILL]`
- **Screenshot:** `[TO FILL]`

### Assistant's independent check *(ground truth from repo files — NOT CodeZero output)*
Top-level layout of `..\full-stack-fastapi-template`:
- `backend/`: FastAPI Python backend
  - `backend/app/main.py` — app entry point
  - `backend/app/models.py` — database & API models
  - `backend/app/crud.py` — CRUD database helpers
  - `backend/app/api/` — API routes (e.g., `login.py`, `users.py`, `items.py`)
  - `backend/app/core/` — core settings/security
  - `backend/app/alembic/` & `backend/alembic.ini` — migrations
  - `backend/app/email-templates/`, `backend/app/initial_data.py`, `backend/app/utils.py`
  - `backend/scripts/` — format, lint, prestart, test scripts
  - `backend/tests/` — pytest backend tests (`api/`, `crud/`, `scripts/`, `utils/`, `conftest.py`)
- `frontend/`: React/TypeScript/Vite frontend
  - `frontend/src/` (`client/`, `components/`, `hooks/`, `lib/`, `routes/`, `main.tsx`, `routeTree.gen.ts`)
  - `frontend/tests/` — Playwright end-to-end tests (`*.spec.ts`)
  - `frontend/openapi-ts.config.ts`, `frontend/vite.config.ts`, `frontend/package.json`
- `packages/react-email/` — email templates package
- `scripts/` — repo helper scripts (including `generate-client.sh`)
- `hooks/` — template generation hook (`post_gen_project.py`)
- `.github/workflows/`, `.vscode/`, `compose.yml`, `compose.override.yml`, `compose.deploy.yml`, `pyproject.toml`, `package.json`, `README.md`

---

## (b) What calls `get_user_by_email`?

### My CodeZero results *(to fill by you)*
- **CodeZero answer:** `[TO FILL]`
- **How it helped:** `[TO FILL]`
- **What I checked myself:** `[TO FILL]`
- **What was hard:** `[TO FILL]`
- **Screenshot:** `[TO FILL]`

### Assistant's independent check *(ground truth from repo files — NOT CodeZero output)*
Definition:
- `backend/app/crud.py:34` — `def get_user_by_email(*, session: Session, email: str) -> User | None:`

Non-test callers (8 matches — identical to `report.html`):
- `backend/app/crud.py:46` (`authenticate`)
- `backend/app/api/routes/login.py:58` (`recover_password`)
- `backend/app/api/routes/login.py:85` (`reset_password`)
- `backend/app/api/routes/login.py:109` (`recover_password_html_content`)
- `backend/app/api/routes/users.py:61` (`create_user`)
- `backend/app/api/routes/users.py:90` (`update_user_me`)
- `backend/app/api/routes/users.py:151` (`register_user`)
- `backend/app/api/routes/users.py:204` (`update_user`)

Test & test-utility callers (5 matches — identical to `report.html`):
- `backend/tests/api/routes/test_users.py:55`
- `backend/tests/api/routes/test_users.py:74`
- `backend/tests/api/routes/test_users.py:112`
- `backend/tests/api/routes/test_users.py:496`
- `backend/tests/utils/user.py:39` *(helper file inside `tests/`, not a test function itself)*

Frontend references checked (`frontend/src/`): **0 matches** for `get_user_by_email`.

---

## (c) Which tests use `crud.create_item`?

### My CodeZero results *(to fill by you)*
- **CodeZero answer:** `[TO FILL]`
- **How it helped:** `[TO FILL]`
- **What I checked myself:** `[TO FILL]`
- **What was hard:** `[TO FILL]`
- **Screenshot:** `[TO FILL]`

### Assistant's independent check *(ground truth from repo files — NOT CodeZero output)*
Definition:
- `backend/app/crud.py:63` — `def create_item(*, session: Session, item_in: ItemCreate, owner_id: uuid.UUID) -> Item:`

Note on same-named symbol:
- `backend/app/api/routes/items.py:62` also defines a route handler named `def create_item(...)` (not `crud.create_item`).

Direct call in `backend/tests/` (1 match):
- `backend/tests/utils/item.py:16` — inside helper `create_random_item(db: Session)` (defined at line `9`)

Indirect callers via `create_random_item` in `backend/tests/api/routes/test_items.py` (8 calls across 7 test functions):
- line `30` in `test_read_item` (line `27`)
- line `58` in `test_read_item_not_enough_permissions` (line `55`)
- lines `71`, `72` in `test_read_items` (line `68`)
- line `85` in `test_update_item` (line `82`)
- line `117` in `test_update_item_not_enough_permissions` (line `114`)
- line `132` in `test_delete_item` (line `129`)
- line `157` in `test_delete_item_not_enough_permissions` (line `154`)

*(Note: `test_create_item` at `test_items.py:10` calls the API route via HTTP rather than calling `crud.create_item` or `create_random_item` directly — worth checking if you run the CodeZero prompt.)*
