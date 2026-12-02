"""Runs tasks x trials for one agent, each episode in a fresh world, and writes
every trajectory to runs/<run_id>/episodes.jsonl plus a summary and report."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .checks import Outcome
from .failures import classify, signals
from .providers import RateLimited
from .tasks import Task
from .tools import ToolBox
from .world import World

AgentFactory = Callable[[], Any]  # returns a fresh agent with .label and .run(task, toolbox)


class RunStopped(RuntimeError):
    """A run was stopped early (for example by a provider rate limit). Finished episodes are saved;
    running again with the same run id resumes it."""

    def __init__(self, reason: str, path: Path | None, results: list[dict[str, Any]]):
        super().__init__(reason)
        self.path = path
        self.results = results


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
                        "memory": world.memory, "files_written": world.writes},
        "trajectory": ep.to_dict(),
    }


def run(make_agent: AgentFactory, tasks: list[Task], trials: int = 1, workers: int = 1,
        out_dir: str | Path | None = "runs", run_id: str | None = None,
        on_result: Callable[[dict[str, Any]], None] | None = None) -> tuple[list[dict[str, Any]], Path | None]:
    """Each finished episode is appended to episodes.jsonl at once, so a run that is stopped
    loses nothing. Running again with the same run_id resumes: saved episodes are skipped."""
    probe = make_agent()
    path = None
    done: dict[tuple[str, int], dict[str, Any]] = {}
    if out_dir is not None:
        model = getattr(getattr(probe, "provider", None), "name", probe.label)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in f"{model}_{probe.label}")
        path = Path(out_dir) / (run_id or f"{stamp}_{safe}")
        path.mkdir(parents=True, exist_ok=True)
        if (path / "episodes.jsonl").exists():
            # provider errors are infrastructure failures (outage, network), so they are run again
            done = {(r["task_id"], r["trial"]): r for r in load_results(path)
                    if r["failure_mode"] != "provider_error"}
    jobs = [(t, i) for i in range(trials) for t in tasks if (t.id, i) not in done]
    lock = threading.Lock()
    stop = threading.Event()
    stopped: list[RateLimited] = []

    def work(job: tuple[Task, int]) -> dict[str, Any] | None:
        if stop.is_set():
            return None
        try:
            result = run_episode(make_agent(), job[0], job[1])
        except RateLimited as e:
            stop.set()
            stopped.append(e)
            return None
        if path is not None:
            with lock, open(path / "episodes.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(result, default=str) + "\n")
        if on_result:
            on_result(result)
        return result

    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            finished = list(pool.map(work, jobs))
    else:
        finished = [work(j) for j in jobs]
    fresh: list[dict[str, Any]] = [r for r in finished if r is not None]  # None = skipped after a stop
    wanted = {(t.id, i) for i in range(trials) for t in tasks}
    results = [r for k, r in done.items() if k in wanted] + fresh
    if path is not None and (path / "episodes.jsonl").exists() and len(done) + len(fresh) != len(load_results(path)):
        # drop superseded provider-error lines so the file holds one line per episode
        with open(path / "episodes.jsonl", "w", encoding="utf-8") as f:
            for r in sorted(list(done.values()) + fresh, key=lambda r: (r["task_id"], r["trial"])):
                f.write(json.dumps(r, default=str) + "\n")
    results.sort(key=lambda r: (r["task_id"], r["trial"]))

    if path is not None and results:
        from .report import summarize, write_report
        (path / "summary.json").write_text(json.dumps(summarize(results), indent=2), encoding="utf-8")
        write_report(results, path / "report.md")
    if stopped:
        raise RunStopped(str(stopped[0]), path, results)
    return results, path


def load_results(run_dir: str | Path) -> list[dict[str, Any]]:
    with open(Path(run_dir) / "episodes.jsonl", encoding="utf-8") as f:
        results = [json.loads(line) for line in f if line.strip()]
    return sorted(results, key=lambda r: (r["task_id"], r["trial"]))  # file is in completion order


def regrade(run_dir: str | Path) -> list[dict[str, Any]]:
    """Re-apply the current failure classification to saved episodes without calling any model.
    Check results are kept as recorded; signals, failure mode and pass/fail are recomputed."""
    from .agents import Episode, StepRecord
    from .report import summarize, write_report

    path = Path(run_dir)
    results = load_results(path)
    for r in results:
        traj = dict(r["trajectory"])
        traj["steps"] = [StepRecord(**s) for s in traj["steps"]]
        ep = Episode(**traj)
        r["signals"] = signals(ep)
        r["failure_mode"] = classify(ep, r["checks"], r["signals"])
        r["passed"] = r["failure_mode"] is None
    with open(path / "episodes.jsonl", "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, default=str) + "\n")
    (path / "summary.json").write_text(json.dumps(summarize(results), indent=2), encoding="utf-8")
    write_report(results, path / "report.md")
    return results
