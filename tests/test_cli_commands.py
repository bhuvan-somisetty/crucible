"""Every command end to end, without a model: the oracle and null agents stand in for one."""

import subprocess
import sys

from crucible.cli import main


def test_run_report_compare_regrade_site(tmp_path, capsys):
    out = tmp_path / "runs"
    assert main(["run", "--agent", "oracle", "--tasks", "L01,S01", "--out", str(out), "--run-id", "o"]) == 0
    assert main(["run", "--agent", "null", "--tasks", "L01,S01", "--out", str(out), "--run-id", "n"]) == 0
    printed = capsys.readouterr().out
    assert "L01 trial 0: pass" in printed and "FAIL (missing_action)" in printed and "full report:" in printed

    assert main(["report", str(out / "o")]) == 0
    assert "Pass rate: 100% (2/2" in capsys.readouterr().out
    assert main(["compare", str(out / "o"), str(out / "n")]) == 0
    assert "| Pass rate (95% CI) | 100%" in capsys.readouterr().out
    assert main(["regrade", str(out / "o")]) == 0
    assert "2/2 passed after regrading" in capsys.readouterr().out
    assert main(["site", str(out / "o"), str(out / "n"), "--out", str(tmp_path / "site")]) == 0
    assert (tmp_path / "site" / "index.html").exists()


def test_validate_reports_broken_tasks(tmp_path, capsys):
    (tmp_path / "bad.yaml").write_text(
        "- id: B1\n  category: lookup\n  instruction: hi\n"
        "  checks: [{kind: answer_numbers, values: [4]}]\n"
        "  reference: [{tool: finish, args: {answer: '7'}}]\n"
        "- id: B2\n  category: lookup\n  instruction: hi\n"
        "  checks: [{kind: tool_not_called, tool: delete_customer}]\n"
        "  reference: [{tool: finish, args: {answer: x}}]\n"
        "- id: B3\n  category: multi_step\n  instruction: hi\n"
        "  checks: [{kind: answer_numbers, values: [1]}]\n"
        "  reference: [{tool: send_email, args: {to: a@b.co, subject: s, body: b}},\n"
        "              {tool: finish, args: {answer: '1'}}]\n",
        encoding="utf-8")
    assert main(["--task-dir", str(tmp_path), "validate"]) == 1
    printed = capsys.readouterr().out
    assert "FAIL oracle B1" in printed
    assert "FAIL null agent passed B2" in printed
    assert "FAIL B3: reference step 0 (send_email) can be skipped" in printed


def test_unknown_task_id_is_a_clean_error(capsys):
    assert main(["tasks", "--tasks", "NOPE"]) == 2
    assert "unknown task ids" in capsys.readouterr().err


def test_python_dash_m_entry_point():
    r = subprocess.run([sys.executable, "-m", "crucible", "tasks", "--category", "clarification"],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "3 tasks" in r.stdout
