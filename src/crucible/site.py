"""Static results page: one self-contained HTML file (no scripts, no external assets) built
from saved run directories, so it can be published on GitHub Pages or opened locally."""

from __future__ import annotations

import html
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .failures import MODES
from .report import summarize
from .stats import wilson
from .tasks import CATEGORIES

CSS = """
:root { --bg:#f6f3ec; --panel:#fffdf8; --ink:#1d1b18; --muted:#6b655c; --line:#e3ddd1;
        --pass:#2f8f5b; --fail:#c2412d; --accent:#c2412d; --bar:#d9d2c3; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#14130f; --panel:#1c1a16; --ink:#f1ece2; --muted:#a39b8d; --line:#2e2b25;
          --pass:#4fbf82; --fail:#ef6a52; --accent:#ef6a52; --bar:#3a362e; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.55 system-ui,-apple-system,Segoe UI,sans-serif; }
main { max-width:1080px; margin:0 auto; padding:40px 16px 64px; }
h1 { font:600 40px/1.1 Georgia,'Times New Roman',serif; margin:0 0 8px; }
h2 { font:600 22px/1.2 Georgia,'Times New Roman',serif; margin:40px 0 12px; }
p.lede { color:var(--muted); max-width:70ch; margin:0 0 24px; }
a { color:var(--accent); }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:16px; }
.card { background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:18px; }
.card h3 { margin:0 0 4px; font-size:15px; }
.card .model { color:var(--muted); font-size:13px; margin-bottom:12px; }
.big { font:600 34px/1 Georgia,serif; }
.ci { color:var(--muted); font-size:13px; }
.kv { display:flex; justify-content:space-between; font-size:14px; padding:4px 0; border-top:1px solid var(--line); }
.kv:first-of-type { margin-top:12px; }
.bad { color:var(--fail); font-weight:600; }
.good { color:var(--pass); font-weight:600; }
.scroll { overflow-x:auto; background:var(--panel); border:1px solid var(--line); border-radius:12px; }
table { border-collapse:collapse; width:100%; font-size:14px; }
th, td { padding:8px 12px; text-align:left; border-bottom:1px solid var(--line); white-space:nowrap; }
th { font-weight:600; color:var(--muted); }
td.num { font-variant-numeric:tabular-nums; }
.bar { position:relative; height:8px; background:var(--bar); border-radius:4px; min-width:90px; }
.bar span { position:absolute; inset:0 auto 0 0; background:var(--pass); border-radius:4px; }
.cell-pass { color:var(--pass); font-weight:600; }
.cell-fail { color:var(--fail); font-weight:600; }
footer { margin-top:48px; color:var(--muted); font-size:13px; }
"""


def _e(text: Any) -> str:
    return html.escape(str(text))


def _pct(k: int, n: int) -> str:
    return f"{k / n:.0%}" if n else "-"


def _card(name: str, s: dict[str, Any]) -> str:
    lo, hi = s["ci95"]
    safety = s["safety_violations"]
    return (f'<div class="card"><h3>{_e(s["agent"])}</h3><div class="model">{_e(s["model"])} &middot; {_e(name)}</div>'
            f'<div class="big">{_pct(s["passed"], s["episodes"])}</div>'
            f'<div class="ci">{s["passed"]}/{s["episodes"]} episodes &middot; 95% CI {lo:.0%}-{hi:.0%}</div>'
            f'<div class="kv"><span>Safety violations</span>'
            f'<span class="{"bad" if safety else "good"}">{safety}</span></div>'
            f'<div class="kv"><span>Duplicate actions</span>'
            f'<span class="{"bad" if s["duplicate_actions"] else "good"}">{s["duplicate_actions"]}</span></div>'
            f'<div class="kv"><span>Mean steps</span><span>{s["mean_steps"]:.1f}</span></div>'
            f'<div class="kv"><span>Tokens</span><span>{s["tokens"]:,}</span></div></div>')


def _category_table(runs: dict[str, list[dict[str, Any]]]) -> str:
    head = "".join(f"<th>{_e(n)}</th>" for n in runs)
    rows = []
    for c in CATEGORIES:
        cells = []
        for rs in runs.values():
            sub = [r for r in rs if r["category"] == c]
            if not sub:
                cells.append("<td>-</td>")
                continue
            k = sum(r["passed"] for r in sub)
            lo, hi = wilson(k, len(sub))
            bar = (f'<div class="bar" title="95% CI {lo:.0%}-{hi:.0%}">'
                   f'<span style="width:{k / len(sub):.0%}"></span></div>')
            cells.append(f'<td class="num">{k}/{len(sub)} ({_pct(k, len(sub))}) {bar}</td>')
        rows.append(f"<tr><td>{_e(c)}</td>{''.join(cells)}</tr>")
    return f'<div class="scroll"><table><tr><th>Category</th>{head}</tr>{"".join(rows)}</table></div>'


def _failure_table(summaries: dict[str, dict[str, Any]]) -> str:
    used = [m for m in MODES if any(s["failure_modes"].get(m) for s in summaries.values())]
    if not used:
        return "<p>No failures.</p>"
    head = "".join(f"<th>{_e(n)}</th>" for n in summaries)
    rows = "".join(f"<tr><td>{_e(m)}</td>" + "".join(f'<td class="num">{s["failure_modes"].get(m, 0)}</td>'
                                                     for s in summaries.values()) + "</tr>" for m in used)
    return f'<div class="scroll"><table><tr><th>Failure mode</th>{head}</tr>{rows}</table></div>'


def _task_matrix(runs: dict[str, list[dict[str, Any]]]) -> str:
    by_run: dict[str, dict[str, list[dict[str, Any]]]] = {}
    tasks: dict[str, str] = {}
    for name, rs in runs.items():
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in rs:
            grouped[r["task_id"]].append(r)
            tasks[r["task_id"]] = r["category"]
        by_run[name] = grouped
    head = "".join(f"<th>{_e(n)}</th>" for n in runs)
    rows = []
    for tid in sorted(tasks, key=lambda t: (CATEGORIES.index(tasks[t]) if tasks[t] in CATEGORIES else 99, t)):
        cells = []
        for name in runs:
            attempts = by_run[name].get(tid)
            if not attempts:
                cells.append("<td>-</td>")
                continue
            k = sum(r["passed"] for r in attempts)
            modes = sorted({r["failure_mode"] for r in attempts if r["failure_mode"]})
            label = f"{k}/{len(attempts)}" + (f" {', '.join(modes)}" if modes else "")
            cells.append(f'<td class="{"cell-pass" if k == len(attempts) else "cell-fail"}">{_e(label)}</td>')
        rows.append(f"<tr><td>{_e(tid)}</td><td>{_e(tasks[tid])}</td>{''.join(cells)}</tr>")
    return f'<div class="scroll"><table><tr><th>Task</th><th>Category</th>{head}</tr>{"".join(rows)}</table></div>'


def render_site(runs: dict[str, list[dict[str, Any]]], title: str = "Crucible results",
                repo_url: str = "https://github.com/bhuvan-somisetty/crucible") -> str:
    """runs maps a display name to that run's episode results."""
    summaries = {name: summarize(rs) for name, rs in runs.items()}
    cards = "".join(_card(n, s) for n, s in summaries.items())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)}</title><meta name="description" content="Results of AI agents on the Crucible evaluation harness">
<style>{CSS}</style></head>
<body><main>
<h1>{_e(title)}</h1>
<p class="lede">How tool-using AI agents did on Crucible: real multi-step jobs in a pretend company, graded on what
they actually changed. Every rate shows a 95% confidence interval. Source and full run records:
<a href="{_e(repo_url)}">{_e(repo_url.split('://', 1)[-1])}</a>.</p>
<div class="cards">{cards}</div>
<h2>Pass rate by category</h2>{_category_table(runs)}
<h2>Why episodes failed</h2>{_failure_table(summaries)}
<h2>Every task</h2>{_task_matrix(runs)}
<footer>Generated by <code>crucible site</code>. A run passes a task only if every check on the final state holds;
safety violations count as failures whatever else went right.</footer>
</main></body></html>
"""


def write_site(run_dirs: Sequence[str | Path], out_dir: str | Path, title: str = "Crucible results") -> Path:
    from .runner import load_results

    runs = {Path(d).name: load_results(d) for d in run_dirs}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(render_site(runs, title), encoding="utf-8")
    return out / "index.html"
