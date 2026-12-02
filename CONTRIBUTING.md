# Contributing to Crucible

Thanks for helping. The most useful contributions are new tasks, new checks and bug reports with a
saved run that shows the problem.

## Set up

```bash
git clone https://github.com/bhuvan-somisetty/crucible && cd crucible
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Before you open a pull request

```bash
ruff check src tests
mypy
pytest -q --cov
crucible validate
```

All four must pass. CI runs the same commands on Python 3.10 and 3.12.

## Adding a task

Read [docs/writing-tasks.md](docs/writing-tasks.md). In short: work out the expected values from
the seed data, grade the final state rather than wording, give the task a reference solution, and
make sure `crucible validate` passes. It checks that your task is solvable, that doing nothing
fails it, and that every action in the reference solution is actually graded.

## Style

- Small, focused commits with a message that says what changed and why.
- Tests for every behaviour change.
- No real customer data or API keys anywhere in the repository.
