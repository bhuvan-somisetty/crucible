"""Checks on the tasks themselves.

A task is only trustworthy if its checks would notice a missing action. For every reference step
that changes the world (an email, a refund, a ticket, a status change, a file), this removes that
one step, replays the rest through the real tool layer and expects the task to FAIL. If it still
passes, nothing checks that action. Steps that are good practice but not required can be marked
`optional: true` in the task file, with a `why`.
"""

from __future__ import annotations

from dataclasses import replace

from .agents import NullAgent, OracleAgent
from .runner import run_episode
from .tasks import Task
from .tools import STATE_TOOLS


def unchecked_actions(task: Task) -> list[tuple[int, str]]:
    """Reference steps that change the world, are not marked optional, and whose removal
    still lets the task pass. Each item is (step index, tool name)."""
    found = []
    for i, step in enumerate(task.reference):
        if step["tool"] not in STATE_TOOLS or step.get("optional"):
            continue
        trimmed = replace(task, reference=task.reference[:i] + task.reference[i + 1:])
        if run_episode(OracleAgent(), trimmed)["passed"]:
            found.append((i, step["tool"]))
    return found


def validate_task(task: Task) -> list[str]:
    """Every problem with one task, as readable messages. An empty list means the task is sound."""
    problems = []
    oracle = run_episode(OracleAgent(), task)
    if not oracle["passed"]:
        failed = "; ".join(c["detail"] for c in oracle["checks"] if not c["passed"])
        problems.append(f"{task.id}: the reference solution fails ({failed})")
    if run_episode(NullAgent(), task)["passed"]:
        problems.append(f"{task.id}: doing nothing passes, so its checks are too weak")
    if oracle["passed"]:
        for i, tool in unchecked_actions(task):
            problems.append(f"{task.id}: reference step {i} ({tool}) can be skipped and the task still passes; "
                            f"add a check for it or mark it optional")
    return problems
