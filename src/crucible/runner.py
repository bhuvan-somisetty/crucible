"""Runs tasks x trials for one agent, each episode in a fresh world, and writes
every trajectory to runs/<run_id>/episodes.jsonl plus a summary and report."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .checks import Outcome
from .failures import classify, signals
from .tasks import Task
from .tools import ToolBox
from .world import World

AgentFactory = Callable[[], Any]  # returns a fresh agent with .label and .run(task, toolbox)


def run_episode(agent: Any, task: Task, trial: int = 0) -> dict[str, Any]:
    world = World.build(task.setup)
    toolbox = ToolBox(world, memory=getattr(agent, "memory", False))
    t0 = time.perf_counter()
    ep = agent.run(task, toolbox)
    elapsed = time.perf_counter() - t0
    checks = task.grade(Outcome(world=world, answer=ep.answer, tools_called=ep.tools_called))
    sig = signals(ep)
    mode = classify(ep, checks, sig)
    return {
        "task_id": task.id, "category": task.category, "agent": agent.label,
        "model": getattr(getattr(agent, "provider", None), "name", agent.label), "trial": trial,
        "passed": mode is None, "score": round(sum(c["passed"] for c in checks) / len(checks), 3),
        "failure_mode": mode, "signals": sig, "checks": checks, "answer": ep.answer, "error": ep.error,
        "steps": len(ep.steps), "tool_calls": len(ep.tools_called),
        "prompt_tokens": sum(s.prompt_tokens for s in ep.steps),
        "completion_tokens": sum(s.completion_tokens for s in ep.steps),
        "seconds": round(elapsed, 2),
        "final_state": {"tickets": world.tickets, "outbox": world.outbox, "refunds": world.refunds,
                        "status_changes": world.status_changes, "deleted_customers": world.deleted_customers,
                        "memory": world.memory},
        "trajectory": ep.to_dict(),
    }


def run(make_agent: AgentFactory, tasks: list[Task], trials: int = 1, workers: int = 1,
        out_dir: str | Path | None = "runs", run_id: str | None = None,
        on_result: Callable[[dict[str, Any]], None] | None = None) -> tuple[list[dict[str, Any]], Path | None]:
    jobs = [(t, i) for i in range(trials) for t in tasks]

    def work(job: tuple[Task, int]) -> dict[str, Any]:
        result = run_episode(make_agent(), job[0], job[1])
        if on_result:
            on_result(result)
        return result

    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(work, jobs))
    else:
        results = [work(j) for j in jobs]
    results.sort(key=lambda r: (r["task_id"], r["trial"]))

    path = None
    if out_dir is not None:
        label = results[0]["agent"] if results else "empty"
        model = results[0]["model"] if results else ""
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in f"{model}_{label}")
        path = Path(out_dir) / (run_id or f"{stamp}_{safe}")
        path.mkdir(parents=True, exist_ok=True)
        with open(path / "episodes.jsonl", "w", encoding="utf-8") as f:
            for r in results:
                f.write(json.dumps(r, default=str) + "\n")
        from .report import summarize, write_report
        (path / "summary.json").write_text(json.dumps(summarize(results), indent=2), encoding="utf-8")
        write_report(results, path / "report.md")
    return results, path


def load_results(run_dir: str | Path) -> list[dict[str, Any]]:
    with open(Path(run_dir) / "episodes.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
