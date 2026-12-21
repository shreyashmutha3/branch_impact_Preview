# Branch Impact Preview: build and submission pipeline

## System design (target)

```mermaid
flowchart LR
    A[Git diff] --> B[Change detector]
    C[Python files] --> D[AST parser]
    B --> E[Impact analyser]
    D --> E
    E --> F[Risk rules]
    F --> G[CLI: Markdown / HTML]
    F -. proposed .-> H[Code0 Impact view and graph]
```

| Part | Job | Status |
|---|---|---|
| Change detector | Find changed, added and removed functions | Built |
| Impact analyser | Direct callers, API routes, related tests | Built |
| Risk rules | High / Medium / Low with a reason | Stage 2 |
| Report | Markdown, then HTML | Stage 1 adds HTML |
| Code0 integration | Show results in the extension | Proposal only |

Design decisions: local only, no AI or network, uncertain matches are labelled, the analysed code is never executed.

## Stages (finish and check each before the next)

### Stage 1: HTML report
> Act as a principal engineer. Read all files first. Add `--html PATH` to impact.py, writing one self-contained report with a summary count and a section per changed function. Escape all text. Standard library only. Keep existing behaviour. Add a test, run `python -m unittest -v` and show the real output.

### Stage 2: risk labels
> Act as a principal engineer. Add a risk label with its reason to each changed function. High: it has non-test callers or an API route, and no related tests. Medium: it has callers or a route, and related tests. Low: otherwise. Show it in Markdown and HTML. Add a test for each level, run all tests and show the output.

### Stage 3: review
> Act as a strict reviewer. List wrong matches, crashes and misleading wording in this project, most serious first, with an example for each. Do not change code until I approve.

**Stop coding by 7:30 PM, even if a stage is unfinished.** Undo any half-done change.

### Stage 4: explore Code0 (you, by hand, until 9:00 PM)
For 3 to 5 tasks, note: what I wanted, what I did, what Code0 showed, how I verified it (file and line, search, or running it), what was hard. Take screenshots.

### Stage 5: documents (until 11:00 PM)
> Using only my notes and screenshots below, plus this project's README and pipeline, draft: (1) product experience report, (2) at least 10 improvement opportunities with problem, impact and feasibility, in priority order, (3) three separate feature proposals, each with problem, target users, solution, workflow, benefits, technical considerations and dependencies, (4) a PRD for Branch Impact Preview, (5) Code0 usage reflection with 3 to 5 examples. Never invent an observation, result or number. Write [MISSING] where my notes don't cover something. Label targets as targets.
>
> MY NOTES: <paste here>

### Stage 6: check and submit (by 11:30 PM)
- [ ] Product experience report
- [ ] Link to the repository you explored
- [ ] 10 or more opportunities, prioritised
- [ ] 3 feature proposals
- [ ] PRD: problem, objectives, personas, user stories, functional and non-functional requirements, journey and workflow diagrams, wireframes, milestones, success metrics, acceptance criteria
- [ ] 3 to 5 usage examples, each with what you verified
- [ ] No [MISSING] left
- [ ] Prototype described as a prototype
- [ ] Shared links open without sign-in
- [ ] Reply to the email with everything attached
