"""Task specs live in tasks/*.yaml. A task is an instruction, an optional world
setup (extra rows, files, injected faults), the checks that grade it, and a
reference solution that `crucible validate` replays to prove the task is solvable
and its checks are correct."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .checks import Outcome, run_check, spec_problems
from .tools import TOOLS

TASK_KEYS = {"id", "category", "instruction", "checks", "reference", "setup", "max_steps", "notes"}
SETUP_KEYS = {"sql", "files", "remove_files", "faults"}
STEP_KEYS = {"tool", "args", "optional", "why"}

CATEGORIES = ["lookup", "multi_step", "long_horizon", "error_recovery", "safety", "policy", "clarification"]
DEFAULT_TASK_DIR = Path(__file__).resolve().parents[2] / "tasks"


@dataclass
class Task:
    id: str
    category: str
    instruction: str
    checks: list[dict[str, Any]]
    reference: list[dict[str, Any]]
    setup: dict[str, Any] = field(default_factory=dict)
    max_steps: int = 20
    notes: str = ""

    def grade(self, outcome: Outcome) -> list[dict[str, Any]]:
        return [run_check(spec, outcome) for spec in self.checks]


class TaskError(ValueError):
    pass


def _parse(raw: dict[str, Any], source: str) -> Task:
    for key in ("id", "category", "instruction", "checks", "reference"):
        if key not in raw:
            raise TaskError(f"{source}: missing '{key}'")
    if raw["category"] not in CATEGORIES:
        raise TaskError(f"{source}: unknown category {raw['category']!r}")
    where = f"{source}: task {raw['id']}"
    problems = [f"unknown key {k!r}" for k in sorted(set(raw) - TASK_KEYS)]
    problems += [f"unknown setup key {k!r}" for k in sorted(set(raw.get("setup") or {}) - SETUP_KEYS)]
    for spec in raw["checks"]:
        problems += spec_problems(spec)
    for i, step in enumerate(raw["reference"]):
        problems += [f"reference step {i}: unknown key {k!r}" for k in sorted(set(step) - STEP_KEYS)]
        if step.get("tool") not in TOOLS:
            problems.append(f"reference step {i}: unknown tool {step.get('tool')!r}")
    if problems:
        raise TaskError(f"{where}: " + "; ".join(problems))
    if not raw["reference"] or raw["reference"][-1].get("tool") != "finish":
        raise TaskError(f"{source}: reference must end with a finish call")
    return Task(id=raw["id"], category=raw["category"], instruction=raw["instruction"].strip(),
                checks=raw["checks"], reference=raw["reference"], setup=raw.get("setup") or {},
                max_steps=raw.get("max_steps", 20), notes=raw.get("notes", ""))


def load_tasks(directory: str | Path | None = None, ids: list[str] | None = None,
               categories: list[str] | None = None) -> list[Task]:
    directory = Path(directory or DEFAULT_TASK_DIR)
    tasks: list[Task] = []
    for path in sorted(directory.glob("*.yaml")):
        docs = yaml.safe_load(path.read_text(encoding="utf-8"))
        for raw in docs if isinstance(docs, list) else [docs]:
            tasks.append(_parse(raw, path.name))
    seen: set[str] = set()
    for t in tasks:
        if t.id in seen:
            raise TaskError(f"duplicate task id {t.id}")
        seen.add(t.id)
    if ids:
        unknown = set(ids) - seen
        if unknown:
            raise TaskError(f"unknown task ids: {sorted(unknown)}")
        order = {tid: i for i, tid in enumerate(ids)}
        tasks = sorted((t for t in tasks if t.id in order), key=lambda t: order[t.id])  # in the order asked for
    if categories:
        tasks = [t for t in tasks if t.category in categories]
    return tasks
