# Master prompt (paste into Antigravity first)

You are helping me extend "Branch Impact Preview", a prototype for a product assessment about the Code0 VS Code extension.

Goal: before pushing, a developer sees which Python functions changed, who may call them, which API routes are affected and which tests look related.

Existing files: impact.py (CLI and analysis), test_impact.py (unit tests), README.md. Read all of them before changing anything.

Rules:
- Python standard library and Git only. No AI models, APIs or paid services.
- Keep it small. Change only what the current task asks for.
- Never present a guess as a fact. Keep confidence labels and the limits note.
- Add a test for each new behaviour and run `python -m unittest -v`.
- Show me the real test output. Do not claim something works unless you ran it.
- Explain each change in simple words so I can defend it in an interview.

# Task prompts (one at a time, run tests after each)

1. Explain impact.py function by function. Do not change code.
2. Add a `--json` option that prints the changes (without AST objects) as JSON. Add a test.
3. Add a `--html` option that writes one self-contained HTML report with a section per changed function. Escape all text. No external links or libraries. Add a test.
4. Add a risk label: High if a changed function has callers or an API route but no related tests, Medium if it has callers and tests, Low otherwise. Show the reason next to the label. Add tests.
5. Review the code for wrong matches and crashes. List the problems first and wait for my approval before fixing.
