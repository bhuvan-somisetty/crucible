"""Command line: crucible tasks | validate | run | report | compare | regrade | site."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .agents import NullAgent, OracleAgent, ToolAgent
from .providers import make_provider
from .report import compare, render
from .runner import RunStopped, load_results, regrade, run
from .site import write_site
from .tasks import CATEGORIES, load_tasks
from .validate import unchecked_actions


def _tasks(args: argparse.Namespace):
    ids = args.tasks.split(",") if getattr(args, "tasks", None) else None
    cats = args.category.split(",") if getattr(args, "category", None) else None
    return load_tasks(args.task_dir, ids=ids, categories=cats)


def cmd_tasks(args: argparse.Namespace) -> int:
    tasks = _tasks(args)
    for t in tasks:
        first = t.instruction.splitlines()[0]
        print(f"{t.id:<5} {t.category:<15} {len(t.checks)} checks  {first[:80]}")
    print(f"\n{len(tasks)} tasks")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    """Every task must pass under the oracle (solvable, checks correct), fail under the null
    agent (cannot be passed by doing nothing), and fail if any required action is skipped."""
    tasks = _tasks(args)
    oracle, _ = run(OracleAgent, tasks, out_dir=None)
    null, _ = run(NullAgent, tasks, out_dir=None)
    bad = False
    for r in oracle:
        if not r["passed"]:
            bad = True
            print(f"FAIL oracle {r['task_id']}: " + "; ".join(c["detail"] for c in r["checks"] if not c["passed"]))
    for r in null:
        if r["passed"]:
            bad = True
            print(f"FAIL null agent passed {r['task_id']}: its checks are too weak")
    unchecked = [(t.id, i, tool) for t in tasks for i, tool in unchecked_actions(t)]
    for tid, i, tool in unchecked:
        bad = True
        print(f"FAIL {tid}: reference step {i} ({tool}) can be skipped and the task still passes")
    print(f"oracle {sum(r['passed'] for r in oracle)}/{len(oracle)} passed, "
          f"null {sum(r['passed'] for r in null)}/{len(null)} passed, "
          f"unchecked actions {len(unchecked)}")
    return 1 if bad else 0


def cmd_run(args: argparse.Namespace) -> int:
    tasks = _tasks(args)
    if args.agent in ("oracle", "null"):
        def factory():
            return OracleAgent() if args.agent == "oracle" else NullAgent()
    else:
        if not args.model:
            print("--model is required, e.g. --model groq:openai/gpt-oss-120b", file=sys.stderr)
            return 2
        provider = make_provider(args.model, args.temperature)

        def factory():
            return ToolAgent(provider, planning=args.agent == "plan", memory=args.memory, history_window=args.window)

    def progress(r):
        mark = "pass" if r["passed"] else f"FAIL ({r['failure_mode']})"
        print(f"  {r['task_id']} trial {r['trial']}: {mark}  [{r['steps']} steps]", flush=True)

    try:
        results, path = run(factory, tasks, trials=args.trials, workers=args.workers, out_dir=args.out,
                            run_id=args.run_id, on_result=progress)
    except RunStopped as e:
        print(f"\nstopped early: {e}", file=sys.stderr)
        if e.path is not None:
            print(f"{len(e.results)} episode(s) saved in {e.path}. Resume later with the same command plus "
                  f"--run-id {e.path.name}", file=sys.stderr)
        return 3
    print()
    print(render(results).split("## By category")[0].strip())
    assert path is not None  # the CLI always saves runs (out_dir defaults to "runs")
    print(f"\nfull report: {path / 'report.md'}")
    return 0


def _prices(args: argparse.Namespace):
    if (args.price_in is None) != (args.price_out is None):
        raise ValueError("give both --price-in and --price-out (USD per million tokens)")
    return (args.price_in, args.price_out) if args.price_in is not None else None


def cmd_report(args: argparse.Namespace) -> int:
    prices = _prices(args)  # check the options before reading any files
    print(render(load_results(args.run_dir), prices))
    return 0


def cmd_regrade(args: argparse.Namespace) -> int:
    for d in args.run_dirs:
        results = regrade(d)
        print(f"{d}: {sum(r['passed'] for r in results)}/{len(results)} passed after regrading")
    return 0


def cmd_site(args: argparse.Namespace) -> int:
    dirs = [Path(d) for d in args.run_dirs]
    if not dirs:
        dirs = sorted(p.parent for p in Path(args.results).glob("*/*/episodes.jsonl"))
    if not dirs:
        print("no runs found", file=sys.stderr)
        return 2
    path = write_site(dirs, args.out, args.title)
    print(f"wrote {path} from {len(dirs)} run(s)")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    prices = _prices(args)
    print(compare({Path(d).name: load_results(d) for d in args.run_dirs}, prices))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="crucible", description="Evaluation harness for tool-using LLM agents.")
    p.add_argument("--task-dir", default=None, help="directory of task YAML files (default: ./tasks)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def filters(sp):
        sp.add_argument("--tasks", help="comma-separated task ids")
        sp.add_argument("--category", help="comma-separated categories: " + ", ".join(CATEGORIES))

    filters(sub.add_parser("tasks", help="list tasks"))
    filters(sub.add_parser("validate", help="check every task with the oracle and null agents"))
    r = sub.add_parser("run", help="run an agent over the tasks")
    filters(r)
    r.add_argument("--model", help="provider:model, e.g. groq:openai/gpt-oss-120b")
    r.add_argument("--agent", choices=["react", "plan", "oracle", "null"], default="react")
    r.add_argument("--memory", action="store_true", help="give the agent a remember tool and pinned notes")
    r.add_argument("--window", type=int, default=None, help="keep only the last N steps in context")
    r.add_argument("--trials", type=int, default=1)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--temperature", type=float, default=0.0)
    r.add_argument("--out", default="runs")
    r.add_argument("--run-id", default=None)
    rep = sub.add_parser("report", help="print the report for a run")
    rep.add_argument("run_dir")
    rep.add_argument("--price-in", type=float, help="USD per million prompt tokens, to show the cost")
    rep.add_argument("--price-out", type=float, help="USD per million completion tokens, to show the cost")
    rg = sub.add_parser("regrade", help="re-apply the failure classification to saved runs (no model calls)")
    rg.add_argument("run_dirs", nargs="+")
    st = sub.add_parser("site", help="build a static HTML results page")
    st.add_argument("run_dirs", nargs="*", help="run directories (default: every run under --results)")
    st.add_argument("--results", default="results", help="folder searched when no run directories are given")
    st.add_argument("--out", default="site")
    st.add_argument("--title", default="Crucible results")
    cmp_ = sub.add_parser("compare", help="compare runs side by side")
    cmp_.add_argument("run_dirs", nargs="+")
    cmp_.add_argument("--price-in", type=float, help="USD per million prompt tokens, to show the cost")
    cmp_.add_argument("--price-out", type=float, help="USD per million completion tokens, to show the cost")

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="  [%(levelname)s] %(message)s", stream=sys.stderr)
    handlers = {"tasks": cmd_tasks, "validate": cmd_validate, "run": cmd_run, "report": cmd_report,
                "regrade": cmd_regrade, "compare": cmd_compare, "site": cmd_site}
    try:
        return handlers[args.cmd](args)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
