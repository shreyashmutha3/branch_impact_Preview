# Improvement Opportunities for Code0 (CodeZero)

**Author:** Shreyash Anand Mutha

> **Honesty note:** Hands-on exploration of the Code0 (CodeZero) VS Code extension was **not completed** before this submission was prepared. Therefore, no real Code0 observations are claimed below. Every statement about what Code0 currently does or lacks is marked as an **assumption** (and overlaps with *Functions* view and *Planned mode* referenced in `PIPELINE.md` are explicitly flagged for verification).

Ranked from highest priority (**P0**) to lower priority (**P2**), based on expected user impact and feasibility.

| # | Opportunity | Priority | User Impact | Feasibility | May Code0 already have this? (unverified) | Hands-on Code0 status |
|---|---|---|---|---|---|---|
| 1 | **Evidence-linked answers with clickable file & line citations** | P0 | High | High | Possibly partial *(assumption: chat may cite files)* | Not completed in Code0 |
| 2 | **Confidence labels and uncertainty warnings** | P0 | High | High | Unknown *(assumption)* | Not completed in Code0 |
| 3 | **Branch Impact Preview (pre-push diff impact)** | P0 | High | Medium | Unlikely in local/no-AI form *(assumption)* | Prototype built (`impact.py` + `webapp/`) |
| 4 | **Related test discovery (direct calls + API URLs)** | P1 | High | Medium | Possibly partial via chat/search *(assumption)* | Prototype built (`impact.py`) |
| 5 | **Call-graph / caller accuracy (imports & aliases)** | P1 | High | Medium | Possibly partial via *Functions* view *(from pipeline; unverified)* | Identified from prototype limits |
| 6 | **Guided Repo Onboarding (structured entry-point map)** | P1 | High | Medium | Possibly partial via chat & *Functions* view *(assumption)* | Not completed in Code0 |
| 7 | **Plan-mode completeness checklist (model/API/UI/tests)** | P1 | Medium | High | *Planned mode* exists *(from pipeline)*; checklist unverified | Not completed in Code0 |
| 8 | **Transitive (multi-hop) impact view** | P1 | Medium | Medium | Possibly partial via *Functions* view *(assumption)* | Identified from prototype limits |
| 9 | **Offline / local-only static analysis mode** | P2 | Medium | High | Unknown *(assumption)* | Design choice in prototype |
| 10 | **Cross-language API tracing (Python backend to frontend)** | P2 | High | Low | Possibly partial via *Functions* view *(assumption)* | Target repo uses Python + TS |
| 11 | **Exportable, shareable impact report (Markdown/HTML)** | P2 | Low–Medium | High | Unknown *(assumption)* | Prototype built (`impact.py`) |
| 12 | **Saved verification log per question or task** | P2 | Medium | High | Unknown *(assumption)* | Not completed in Code0 |

---

## Details

### 1. Evidence-linked answers with clickable file and line citations (P0)
- **Problem:** Without exact file/line links, developers have to search manually to trust an answer. *(Assumption — verify in Code0.)*
- **User impact:** Saves verification time and reduces the risk of acting on incomplete or wrong output.
- **Feasibility:** High. Attach verified `path:line` links plus short quoted snippets.
- **Code0 exploration status:** Not completed in Code0.

### 2. Confidence labels and uncertainty warnings (P0)
- **Problem:** Static heuristics and AI answers can both miss dynamic calls, callbacks, or aliases. Showing guesses as facts misleads developers. *(Assumption — verify how Code0 signals uncertainty.)*
- **User impact:** Builds honest trust; developers know immediately what to double-check.
- **Feasibility:** High. Add simple tags (`likely`, `name match only`, `unverified`) and a limits note.
- **Code0 exploration status:** Not completed in Code0.

### 3. Branch Impact Preview inside VS Code (P0)
- **Problem:** Developers need a fast, low-cost way to see what their uncommitted work or branch may break before pushing.
- **User impact:** Safer, faster self-review right before commit or PR creation.
- **Feasibility:** Medium. A local Python + Git **prototype** (`impact.py`) and companion web app (`webapp/`) already demonstrate the core workflow.
- **Code0 exploration status:** Not completed in Code0; verified locally via the prototype.

### 4. Related test discovery by call and URL (P1)
- **Problem:** In API projects (like FastAPI), tests often call an HTTP URL instead of invoking the route handler function directly.
- **User impact:** Helps developers run the right tests first and spot missing test matches early.
- **Feasibility:** Medium. Demonstrated in `impact.py` (`route_tests`), though it is not real coverage.
- **Code0 exploration status:** Not completed in Code0; verified locally via the prototype.

### 5. Better caller resolution (imports, classes, aliases, fixtures) (P1)
- **Problem:** Matching callers only by function name creates false positives (e.g., `crud.create_item` vs. route handler `items.create_item`) and misses aliases or helper wrappers.
- **User impact:** Less noise and fewer missed callers during impact checks.
- **Feasibility:** Medium. Use scope/import resolution, LSP references, or symbol tables.
- **Code0 exploration status:** Discovered from prototype review and independent repo inspection.

### 6. Guided Repo Onboarding view (P1)
- **Problem:** New developers opening a large repo often ask ad-hoc prompts to find entry points, models, migrations, routes, and tests. *(Assumption — verify whether Code0 offers a guided map.)*
- **User impact:** Shorter ramp-up time and consistent repo maps.
- **Feasibility:** Medium. Combine static repo scanning with a repeatable 5-stop checklist.
- **Code0 exploration status:** Not completed in Code0.

### 7. Plan-mode completeness checklist (P1)
- **Problem:** When planning a feature (like adding a field to `items`), it is easy to overlook migrations, schemas, frontend forms, or tests. *(Assumption — verify Code0's Planned mode.)*
- **User impact:** Catches missing layers before code is edited.
- **Feasibility:** High. Pair plans with a checklist tailored to detected repo layers.
- **Code0 exploration status:** Not completed in Code0.

### 8. Multi-hop (transitive) impact view (P1)
- **Problem:** Direct-only callers hide indirect test/code impact (for example, `crud.create_item` → `tests/utils/item.py:create_random_item` → 7 test functions in `test_items.py`).
- **User impact:** Clearer blast radius with bounded depth expansion.
- **Feasibility:** Medium. Graph traversal with configurable depth and cycle protection.
- **Code0 exploration status:** Discovered from prototype limits and independent repo inspection.

### 9. Local-only / no-network analysis mode (P2)
- **Problem:** Some teams cannot send source code to external AI APIs or want instant offline checks. *(Assumption — verify Code0's network requirements.)*
- **User impact:** Supports privacy-sensitive teams and zero-token core checks.
- **Feasibility:** High for AST + Git analysis, as shown by the prototype.
- **Code0 exploration status:** Not completed in Code0.

### 10. Cross-language tracing (backend API to frontend calls) (P2)
- **Problem:** Full-stack repos split a single user flow across Python endpoints and TypeScript/React clients.
- **User impact:** Lets developers trace end-to-end API contract changes.
- **Feasibility:** Low (higher complexity). Requires OpenAPI/client generator matching.
- **Code0 exploration status:** Not completed in Code0.

### 11. Exportable, shareable reports (Markdown and self-contained HTML) (P2)
- **Problem:** Chat output is awkward to attach cleanly to pull requests or review offline.
- **User impact:** One consistent, escaped summary for reviews.
- **Feasibility:** High. Built in the `impact.py` prototype (`--output` and `--html`).
- **Code0 exploration status:** Not completed in Code0; verified locally via the prototype.

### 12. Saved verification checklist per task (P2)
- **Problem:** Manual verification notes get lost as chat scrolls away. *(Assumption.)*
- **User impact:** Makes review checks reproducible.
- **Feasibility:** High. Let users mark citations checked and export a summary.
- **Code0 exploration status:** Not completed in Code0.
