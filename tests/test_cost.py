import pytest

from crucible.cli import main
from crucible.report import compare, cost, render, summarize


def ep(task, passed, prompt, completion):
    return {"task_id": task, "category": "lookup", "agent": "a", "model": "m", "trial": 0, "passed": passed,
            "score": 1.0 if passed else 0.0, "failure_mode": None if passed else "wrong_answer", "steps": 2,
            "prompt_tokens": prompt, "completion_tokens": completion, "checks": [], "error": None,
            "signals": {"invalid_args": 0, "unknown_tool": 0}}


RUN = [ep("L01", True, 600_000, 100_000), ep("L02", False, 400_000, 100_000)]


def test_cost_arithmetic():
    s = summarize(RUN)
    assert s["prompt_tokens"] == 1_000_000 and s["completion_tokens"] == 200_000
    assert cost(s, (0.5, 2.0)) == pytest.approx(0.5 + 0.4)


def test_report_shows_cost_per_passed_task():
    text = render(RUN, (0.5, 2.0))
    assert "Cost: $0.9000" in text and "$0.9000 per passed task" in text
    assert "Cost:" not in render(RUN)  # no prices given, no cost shown


def test_compare_shows_cost_rows():
    table = compare({"a": RUN, "b": RUN}, (0.5, 2.0))
    assert "| Cost (USD) | $0.9000 | $0.9000 |" in table and "Cost per passed task" in table


def test_cli_needs_both_prices(tmp_path, capsys):
    assert main(["report", str(tmp_path), "--price-in", "0.5"]) == 2
    assert "give both --price-in and --price-out" in capsys.readouterr().err


def test_cli_cost_on_a_real_run(capsys):
    assert main(["report", "results/2026-12-02/qwen3.8-27b_react", "--price-in", "1", "--price-out", "1"]) == 0
    assert "Cost: $0.1891" in capsys.readouterr().out  # 189,092 tokens at $1 per million
