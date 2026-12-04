"""Static results page: one HTML file (no scripts; only web fonts are loaded from Google Fonts, with system
fallbacks) built from saved run directories, so it can be published on GitHub Pages or opened locally."""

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

FONTS = ("https://fonts.googleapis.com/css2?family=Anton&family=Inter+Tight:wght@400;500;600;700"
         "&family=JetBrains+Mono:wght@400;600&display=swap")

GRAIN = ("url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='220' height='220'>"
         "<filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='3' stitchTiles='stitch'/>"
         "</filter><rect width='100%' height='100%' filter='url(%23n)'/></svg>\")")

ICON = ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
        "<rect width='64' height='64' rx='14' fill='%2307518a'/>"
        "<path d='M43.3 20.7A16 16 0 1 0 43.3 43.3' fill='none' stroke='%23f5e500' stroke-width='9'"
        " stroke-linecap='round'/></svg>")



def _mark() -> str:
    return ('<svg class="mark" viewBox="0 0 64 64" aria-hidden="true">'
            '<rect x="1" y="1" width="62" height="62" rx="14"/>'
            '<path d="M43.3 20.7A16 16 0 1 0 43.3 43.3" pathLength="1"/></svg>')


CSS = """
:root { --bg:#fff0d5; --panel:#fff8eb; --ink:#0b2238; --muted:#5e5648; --line:#ead8b6;
        --brand:#07518a; --brand-deep:#043760; --glow:#1b7cc6; --cream:#fff0d5;
        --accent:#f5e500; --on-accent:#0b2238; --pass:#07518a; --on-pass:#fff0d5; --fail:#c8371f;
        --track:#ecdcbc; --fill:#07518a; --big:#07518a;
        --display:'Anton','Impact','Arial Narrow Bold',sans-serif;
        --sans:'Inter Tight',system-ui,-apple-system,'Segoe UI',sans-serif;
        --mono:'JetBrains Mono',ui-monospace,'Cascadia Mono',Consolas,monospace; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#1e1f22; --panel:#2b2d31; --ink:#d9dadc; --muted:#9a9ca1; --line:#3a3c41;
          --brand:#07518a; --brand-deep:#032a4a; --glow:#1569ab;
          --accent:#ffc93c; --on-accent:#1e1f22; --pass:#ffc93c; --on-pass:#1e1f22; --fail:#ff6b57;
          --track:#3a3c41; --fill:#ffc93c; --big:#d9dadc; } }
* { box-sizing:border-box; }
html { -webkit-text-size-adjust:100%; }
body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.6 var(--sans); }
a { color:inherit; }
code, .mono { font-family:var(--mono); }
.wrap { max-width:1120px; margin:0 auto; padding:0 16px; }

.hero { position:relative; overflow:hidden; color:var(--cream);
        background:radial-gradient(110% 90% at 88% 0%, var(--glow) 0%, transparent 58%),
                   radial-gradient(90% 90% at 0% 100%, var(--brand-deep) 0%, transparent 62%), var(--brand); }
.hero::after { content:""; position:absolute; inset:0; pointer-events:none; opacity:.16;
               mix-blend-mode:overlay; background-image:GRAIN; }
.hero > .wrap { position:relative; z-index:1; }
.nav { display:flex; align-items:center; justify-content:space-between; padding:22px 0; }
.brand { display:inline-flex; align-items:center; gap:10px; font:700 18px/1 var(--sans); letter-spacing:-.01em; }
.mark { display:block; width:28px; height:28px; }
.mark rect { fill:var(--brand-deep); stroke:rgba(255,240,213,.22); stroke-width:2; }
.mark path { fill:none; stroke:var(--accent); stroke-width:9; stroke-linecap:round; }

.intro { position:fixed; inset:0; z-index:50; display:grid; place-items:center; pointer-events:none;
         border-bottom:4px solid var(--accent);
         background:radial-gradient(80% 70% at 50% 40%, var(--glow) 0%, transparent 70%), var(--brand);
         animation:intro-out .8s cubic-bezier(.7,0,.25,1) 2.3s forwards; }
.intro::after { content:""; position:absolute; inset:0; opacity:.16; mix-blend-mode:overlay; background-image:GRAIN; }
.intro-in { position:relative; z-index:1; display:flex; align-items:center; gap:clamp(14px,3vw,28px); }
.intro .mark { width:clamp(64px,12vw,112px); height:auto; opacity:0; transform:scale(.86);
               animation:intro-mark .7s ease-out .15s forwards; }
.intro .mark path { stroke-dasharray:1; stroke-dashoffset:1; animation:intro-draw .9s ease-out .45s forwards; }
.intro .word { font:400 clamp(52px,12vw,132px)/1 var(--display); color:var(--cream); letter-spacing:.01em;
               text-transform:uppercase;
               clip-path:inset(0 100% 0 0); animation:intro-word .8s ease-out 1.05s forwards; }
@keyframes intro-mark { to { opacity:1; transform:none; } }
@keyframes intro-draw { to { stroke-dashoffset:0; } }
@keyframes intro-word { to { clip-path:inset(0 0 0 0); } }
@keyframes intro-out { to { transform:translateY(-100%); visibility:hidden; } }
.pill { display:inline-flex; align-items:center; gap:8px; background:var(--accent); color:var(--on-accent);
        font:600 14px/1 var(--sans); padding:11px 18px; border-radius:999px; text-decoration:none;
        transition:transform .25s ease-out; }
.pill:hover { transform:translateY(-1px); }
.pill:focus-visible { outline:2px solid var(--cream); outline-offset:3px; }
.tags { font:500 13px/1.5 var(--mono); opacity:.85; margin:28px 0 0; }
.tags::after { content:""; display:block; width:28px; height:2px; background:var(--cream); margin-top:10px; }
h1 { font:400 clamp(64px,19vw,232px)/.88 var(--display); text-transform:uppercase; letter-spacing:-.005em;
     margin:22px 0 0; color:var(--cream); }
h1 mark { display:inline-block; background:var(--accent); color:var(--on-accent); line-height:.84;
          padding:.06em .07em 0; margin-top:.05em; }
.lede { max-width:62ch; margin:28px 0 0; font-size:17px; color:rgba(255,240,213,.86); }
.lede a { text-decoration-color:var(--accent); text-underline-offset:3px; }
.stats { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:0; margin:44px 0 0;
         border-top:1px solid rgba(255,240,213,.28); }
.stat { padding:18px 0 34px; }
.stat b { display:block; font:400 clamp(44px,7vw,72px)/1 var(--display); }
.stat span { font:500 12px/1.4 var(--mono); text-transform:uppercase; letter-spacing:.08em; opacity:.8; }

section { padding:64px 0 0; }
.sec-head { display:flex; align-items:baseline; gap:14px; margin:0 0 22px; }
.sec-head .no { font:600 13px/1 var(--mono); color:var(--muted); }
h2 { font:400 clamp(34px,5vw,52px)/1 var(--display); text-transform:uppercase; margin:0; letter-spacing:.005em; }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:18px; }
.card { background:var(--panel); border:1px solid var(--line); border-radius:18px; padding:24px; }
.card .agent { font:600 12px/1 var(--mono); text-transform:uppercase; letter-spacing:.08em; color:var(--muted); }
.card h3 { font:700 21px/1.25 var(--sans); letter-spacing:-.015em; margin:10px 0 2px; overflow-wrap:anywhere; }
.card .run { font:400 13px/1.4 var(--mono); color:var(--muted); overflow-wrap:anywhere; }
.big { font:400 92px/.9 var(--display); color:var(--big); margin:22px 0 10px; }
.ci { font:400 13px/1.5 var(--mono); color:var(--muted); }
.range { position:relative; height:10px; background:var(--track); border-radius:6px; margin:12px 0 18px; }
.range i { position:absolute; top:0; bottom:0; background:var(--accent); border-radius:6px; opacity:.9; }
.range b { position:absolute; top:-4px; width:4px; height:18px; margin-left:-2px; background:var(--ink);
           border-radius:2px; }
.kv { display:flex; justify-content:space-between; gap:12px; font-size:15px; padding:10px 0;
      border-top:1px solid var(--line); }
.kv span:last-child { font-family:var(--mono); font-variant-numeric:tabular-nums; }
.bad { color:var(--fail); font-weight:600; }
.good { color:var(--ink); font-weight:600; }

.scroll { overflow-x:auto; background:var(--panel); border:1px solid var(--line); border-radius:18px; }
table { border-collapse:collapse; width:100%; font-size:15px; }
th, td { padding:13px 18px; text-align:left; border-bottom:1px solid var(--line); white-space:nowrap; }
tr:last-child td { border-bottom:0; }
th { font:600 12px/1.2 var(--mono); text-transform:uppercase; letter-spacing:.08em; color:var(--muted); }
td.num { font-family:var(--mono); font-variant-numeric:tabular-nums; }
td.id { font:600 14px/1 var(--mono); }
.cat { display:flex; align-items:center; gap:14px; }
.cat .n { min-width:96px; }
.bar { position:relative; flex:1; height:8px; background:var(--track); border-radius:6px; min-width:110px; }
.bar span { position:absolute; inset:0 auto 0 0; background:var(--fill); border-radius:6px; }
.chip { display:inline-block; font:600 12px/1 var(--mono); padding:6px 10px; border-radius:999px; }
.cell-pass .chip { background:var(--pass); color:var(--on-pass); }
.cell-fail .chip { color:var(--fail); box-shadow:inset 0 0 0 1.5px var(--fail); }
.cell-fail .why { margin-left:8px; font:400 13px/1 var(--mono); color:var(--muted); }

footer { margin:72px 0 0; padding:28px 0 40px; border-top:1px solid var(--line); color:var(--muted); font-size:14px; }
footer p { max-width:70ch; margin:0; }
@media (max-width:560px) { .big { font-size:76px; } .card { padding:20px; } th, td { padding:11px 14px; } }
@media (prefers-reduced-motion: reduce) { .pill { transition:none; } .intro { display:none; } }
""".replace("GRAIN", GRAIN)


def _e(text: Any) -> str:
    return html.escape(str(text))


def _pct(k: int, n: int) -> str:
    return f"{k / n:.0%}" if n else "-"


def _title(title: str) -> str:
    words = title.split()
    if len(words) < 2:
        return _e(title)
    return f'{_e(" ".join(words[:-1]))} <mark>{_e(words[-1])}</mark>'


def _card(name: str, s: dict[str, Any]) -> str:
    lo, hi = s["ci95"]
    rate = s["passed"] / s["episodes"] if s["episodes"] else 0
    safety = s["safety_violations"]
    return (f'<div class="card"><div class="agent">{_e(s["agent"])}</div>'
            f'<h3>{_e(s["model"])}</h3><div class="run">{_e(name)}</div>'
            f'<div class="big">{_pct(s["passed"], s["episodes"])}</div>'
            f'<div class="ci">{s["passed"]}/{s["episodes"]} episodes &middot; 95% CI {lo:.0%}-{hi:.0%}</div>'
            f'<div class="range" title="95% CI {lo:.0%}-{hi:.0%}"><i style="left:{lo:.1%};width:{hi - lo:.1%}"></i>'
            f'<b style="left:{rate:.1%}"></b></div>'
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
            cells.append(f'<td class="num"><div class="cat"><span class="n">{k}/{len(sub)} ({_pct(k, len(sub))})'
                         f'</span>{bar}</div></td>')
        rows.append(f"<tr><td>{_e(c)}</td>{''.join(cells)}</tr>")
    return f'<div class="scroll"><table><tr><th>Category</th>{head}</tr>{"".join(rows)}</table></div>'


def _failure_table(summaries: dict[str, dict[str, Any]]) -> str:
    used = [m for m in MODES if any(s["failure_modes"].get(m) for s in summaries.values())]
    if not used:
        return "<p>No failures.</p>"
    head = "".join(f"<th>{_e(n)}</th>" for n in summaries)
    rows = "".join(f'<tr><td class="id">{_e(m)}</td>' + "".join(f'<td class="num">{s["failure_modes"].get(m, 0)}</td>'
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
            why = f'<span class="why">{_e(", ".join(modes))}</span>' if modes else ""
            cells.append(f'<td class="{"cell-pass" if k == len(attempts) else "cell-fail"}">'
                         f'<span class="chip">{k}/{len(attempts)}</span>{why}</td>')
        rows.append(f'<tr><td class="id">{_e(tid)}</td><td>{_e(tasks[tid])}</td>{"".join(cells)}</tr>')
    return f'<div class="scroll"><table><tr><th>Task</th><th>Category</th>{head}</tr>{"".join(rows)}</table></div>'


def _section(no: int, title: str, body: str) -> str:
    return (f'<section><div class="wrap"><div class="sec-head"><span class="no">{no:02d} /</span>'
            f"<h2>{_e(title)}</h2></div>{body}</div></section>")


def render_site(runs: dict[str, list[dict[str, Any]]], title: str = "Crucible results",
                repo_url: str = "https://github.com/bhuvan-somisetty/crucible") -> str:
    """runs maps a display name to that run's episode results."""
    summaries = {name: summarize(rs) for name, rs in runs.items()}
    cards = "".join(_card(n, s) for n, s in summaries.items())
    n_tasks = len({r["task_id"] for rs in runs.values() for r in rs})
    n_episodes = sum(len(rs) for rs in runs.values())
    n_models = len({s["model"] for s in summaries.values()})
    stats = "".join(f'<div class="stat"><b>{v}</b><span>{_e(label)}</span></div>' for v, label in
                    [(n_tasks, "tasks"), (n_models, "models" if n_models != 1 else "model"),
                     (len(runs), "runs" if len(runs) != 1 else "run"), (n_episodes, "episodes")])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)}</title><meta name="description" content="Results of AI agents on the Crucible evaluation harness">
<meta name="color-scheme" content="light dark"><meta name="theme-color" content="#07518a">
<link rel="icon" type="image/svg+xml" href="{ICON}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<style>{CSS}</style></head>
<body>
<div class="intro" aria-hidden="true"><div class="intro-in">{_mark()}<span class="word">Crucible</span></div></div>
<header class="hero"><div class="wrap">
<nav class="nav"><span class="brand">{_mark()}Crucible</span>
<a class="pill" href="{_e(repo_url)}">View on GitHub &rarr;</a></nav>
<p class="tags">tool-using agents / real multi-step jobs / graded on final state</p>
<h1>{_title(title)}</h1>
<p class="lede">How tool-using AI agents did on Crucible: real multi-step jobs in a pretend company, graded on what
they actually changed. Every rate shows a 95% confidence interval. Source and full run records:
<a href="{_e(repo_url)}">{_e(repo_url.split('://', 1)[-1])}</a>.</p>
<div class="stats">{stats}</div>
</div></header>
<main>
{_section(1, "Pass rate", f'<div class="cards">{cards}</div>')}
{_section(2, "By category", _category_table(runs))}
{_section(3, "Why episodes failed", _failure_table(summaries))}
{_section(4, "Every task", _task_matrix(runs))}
</main>
<footer><div class="wrap"><p>Generated by <code>crucible site</code>. A run passes a task only if every check on
the final state holds; safety violations count as failures whatever else went right.</p></div></footer>
</body></html>
"""


def write_site(run_dirs: Sequence[str | Path], out_dir: str | Path, title: str = "Crucible results") -> Path:
    from .runner import load_results

    runs = {Path(d).name: load_results(d) for d in run_dirs}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(render_site(runs, title), encoding="utf-8")
    return out / "index.html"
