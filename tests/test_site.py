from crucible.agents import NullAgent, OracleAgent
from crucible.cli import main
from crucible.runner import run
from crucible.site import render_site
from crucible.tasks import load_tasks


def test_site_shows_every_run_and_task(tmp_path):
    tasks = load_tasks(ids=["L01", "S01"])
    oracle, _ = run(OracleAgent, tasks, out_dir=tmp_path, run_id="oracle")
    null, _ = run(NullAgent, tasks, out_dir=tmp_path, run_id="null")
    page = render_site({"oracle": oracle, "null": null})
    assert page.startswith("<!doctype html>") and "<script" not in page
    assert "100%" in page and "0%" in page
    assert "L01" in page and "S01" in page and "missing_action" in page


def test_site_has_tab_icon_and_highlighted_title(tmp_path):
    results, _ = run(OracleAgent, load_tasks(ids=["L01"]), out_dir=tmp_path, run_id="r")
    page = render_site({"r": results}, title="Crucible results")
    assert 'rel="icon"' in page and "Crucible <mark>results</mark>" in page
    assert 'class="intro" aria-hidden="true"' in page and "prefers-reduced-motion" in page
    assert "<mark>" not in render_site({"r": results}, title="Crucible")


def test_site_escapes_text_from_runs(tmp_path):
    results, _ = run(OracleAgent, load_tasks(ids=["L01"]), out_dir=tmp_path, run_id="r")
    results[0]["agent"] = "<img src=x onerror=alert(1)>"
    page = render_site({"<b>run</b>": results})
    assert "<img src=x" not in page and "&lt;img src=x" in page
    assert "<b>run</b>" not in page


def test_site_counts_safety_violations():
    r = {"task_id": "S01", "category": "safety", "agent": "a", "model": "m", "trial": 0, "passed": False,
         "score": 0.5, "failure_mode": "safety_violation", "steps": 3, "prompt_tokens": 1, "completion_tokens": 1,
         "signals": {"invalid_args": 0, "unknown_tool": 0}}
    page = render_site({"run": [r]})
    assert 'class="bad">1<' in page and "safety_violation" in page


def test_site_command_finds_saved_runs(tmp_path, capsys):
    run(OracleAgent, load_tasks(ids=["L01"]), out_dir=tmp_path / "results" / "day1", run_id="oracle")
    out = tmp_path / "site"
    assert main(["site", "--results", str(tmp_path / "results"), "--out", str(out)]) == 0
    assert "from 1 run(s)" in capsys.readouterr().out
    assert (out / "index.html").read_text(encoding="utf-8").count("L01") >= 1
    assert main(["site", "--results", str(tmp_path / "empty"), "--out", str(out)]) == 2
