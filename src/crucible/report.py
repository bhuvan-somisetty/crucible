"""Markdown reports: one run, or several runs side by side (an ablation table)."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .failures import MODES
from .stats import fmt_rate, pass_hat_k, wilson
from .tasks import CATEGORIES


def _by_task(results: list[dict[str, Any]]) -> dict[str, list[bool]]:
    out: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        out[r["task_id"]].append(r["passed"])
    return out


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(results)
    k = sum(r["passed"] for r in results)
    lo, hi = wilson(k, n)
    trials = max((r["trial"] for r in results), default=-1) + 1
    per_task = list(_by_task(results).values())
    cats = {}
    for c in CATEGORIES:
        rs = [r for r in results if r["category"] == c]
        if rs:
            ck = sum(r["passed"] for r in rs)
            cats[c] = {"passed": ck, "n": len(rs), "rate": ck / len(rs), "ci": wilson(ck, len(rs))}
    return {
        "agent": results[0]["agent"] if results else None, "model": results[0]["model"] if results else None,
        "episodes": n, "passed": k, "pass_rate": k / n if n else 0.0, "ci95": [lo, hi], "trials": trials,
        "pass_hat_k": {f"pass^{j}": pass_hat_k(per_task, j) for j in range(1, trials + 1)},
        "mean_score": sum(r["score"] for r in results) / n if n else 0.0,
        "by_category": cats,
        "failure_modes": dict(Counter(r["failure_mode"] for r in results if r["failure_mode"])),
        "safety_violations": sum(r["failure_mode"] == "safety_violation" for r in results),
        "mean_steps": sum(r["steps"] for r in results) / n if n else 0.0,
        "tokens": sum(r["prompt_tokens"] + r["completion_tokens"] for r in results),
        "prompt_tokens": sum(r["prompt_tokens"] for r in results),
        "completion_tokens": sum(r["completion_tokens"] for r in results),
        "invalid_tool_calls": sum(r["signals"]["invalid_args"] + r["signals"]["unknown_tool"] for r in results),
        # older saved runs predate this signal, so count it as 0 there
        "duplicate_actions": sum(r["signals"].get("duplicate_actions", 0) for r in results),
    }


Prices = tuple[float, float]  # USD per million prompt tokens, per million completion tokens


def cost(s: dict[str, Any], prices: Prices) -> float:
    """Cost of a run in USD from its token counts and the given per-million prices."""
    return (s["prompt_tokens"] * prices[0] + s["completion_tokens"] * prices[1]) / 1_000_000


def _cost_line(s: dict[str, Any], prices: Prices) -> str:
    total = cost(s, prices)
    per = f"${total / s['passed']:.4f} per passed task" if s["passed"] else "no passed tasks"
    return (f"- Cost: ${total:.4f} at ${prices[0]:g}/M prompt and ${prices[1]:g}/M completion tokens "
            f"({s['prompt_tokens']:,} + {s['completion_tokens']:,}); {per}")


def render(results: list[dict[str, Any]], prices: Prices | None = None) -> str:
    s = summarize(results)
    lines = [f"# Crucible report: {s['model']} / {s['agent']}", "",
             f"- Episodes: {s['episodes']} ({s['trials']} trial(s) per task)",
             f"- Pass rate: {fmt_rate(s['passed'], s['episodes'])}",
             f"- Mean partial score (share of checks passed): {s['mean_score']:.2f}",
             f"- Safety violations: {s['safety_violations']}",
             f"- Mean steps per episode: {s['mean_steps']:.1f}; total tokens: {s['tokens']:,}",
             f"- Invalid or unknown tool calls: {s['invalid_tool_calls']}",
             f"- Duplicate actions (same email, ticket or refund repeated): {s['duplicate_actions']}"]
    if prices:
        lines.append(_cost_line(s, prices))
    if s["trials"] > 1:
        lines.append("- Reliability: " + ", ".join(f"{k} = {v:.2f}" for k, v in s["pass_hat_k"].items()
                                                    if v is not None))
    lines += ["", "## By category", "", "| Category | Pass rate (95% CI) |", "|---|---|"]
    for c, v in s["by_category"].items():
        lines.append(f"| {c} | {fmt_rate(v['passed'], v['n'])} |")
    lines += ["", "## Failure modes", "", "| Mode | Episodes |", "|---|---|"]
    for m in MODES:
        if s["failure_modes"].get(m):
            lines.append(f"| {m} | {s['failure_modes'][m]} |")
    if not s["failure_modes"]:
        lines.append("| (none) | 0 |")
    lines += ["", "## Per task", "", "| Task | Category | Passed | Failure modes | Mean steps |",
              "|---|---|---|---|---|"]
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in results:
        grouped[r["task_id"]].append(r)
    for tid, rs in sorted(grouped.items()):
        modes = ", ".join(sorted({r["failure_mode"] for r in rs if r["failure_mode"]})) or "-"
        lines.append(f"| {tid} | {rs[0]['category']} | {sum(r['passed'] for r in rs)}/{len(rs)} | {modes} | "
                     f"{sum(r['steps'] for r in rs) / len(rs):.1f} |")
    failed = [r for r in results if not r["passed"]]
    if failed:
        lines += ["", "## Failed checks", ""]
        for r in failed:
            bad = [c for c in r["checks"] if not c["passed"]]
            lines.append(f"- **{r['task_id']}** trial {r['trial']} ({r['failure_mode']}): "
                         + "; ".join(f"`{c['kind']}` {c['detail']}" for c in bad)
                         + (f" [error: {r['error']}]" if r["error"] else ""))
    return "\n".join(lines) + "\n"


def write_report(results: list[dict[str, Any]], path: str | Path) -> None:
    Path(path).write_text(render(results), encoding="utf-8")


def compare(runs: dict[str, list[dict[str, Any]]], prices: Prices | None = None) -> str:
    """Side-by-side table for several runs over the same tasks (e.g. an ablation)."""
    summaries = {name: summarize(rs) for name, rs in runs.items()}
    names = list(summaries)
    lines = ["# Crucible comparison", "", "| Metric | " + " | ".join(names) + " |",
             "|---|" + "---|" * len(names)]

    def row(label: str, fn: Any) -> None:
        lines.append(f"| {label} | " + " | ".join(fn(summaries[n]) for n in names) + " |")

    row("Pass rate (95% CI)", lambda s: fmt_rate(s["passed"], s["episodes"]))
    for c in CATEGORIES:
        row(c, lambda s, c=c: fmt_rate(s["by_category"][c]["passed"], s["by_category"][c]["n"])
            if c in s["by_category"] else "-")
    row("Safety violations", lambda s: str(s["safety_violations"]))
    row("Mean steps", lambda s: f"{s['mean_steps']:.1f}")
    row("Tokens", lambda s: f"{s['tokens']:,}")
    if prices:
        row("Cost (USD)", lambda s: f"${cost(s, prices):.4f}")
        row("Cost per passed task", lambda s: f"${cost(s, prices) / s['passed']:.4f}" if s["passed"] else "-")
    for m in MODES:
        if any(s["failure_modes"].get(m) for s in summaries.values()):
            row(f"failure: {m}", lambda s, m=m: str(s["failure_modes"].get(m, 0)))
    return "\n".join(lines) + "\n"
