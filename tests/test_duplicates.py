from crucible.agents import ToolAgent
from crucible.providers import ScriptedProvider, call
from crucible.report import render
from crucible.runner import run_episode
from crucible.tasks import load_tasks

M10, E03 = load_tasks(ids=["M10", "E03"])
TOTAL = {"to": "chen.wei@kitemfg.cn", "subject": "Your total", "body": "Your total is 2540.00."}


def agent(*calls):
    return ToolAgent(ScriptedProvider(list(calls) + [call("finish", answer="done")]))


def test_one_email_passes_without_duplicates():
    r = run_episode(agent(call("send_email", **TOTAL)), M10)
    assert r["passed"] and r["signals"]["duplicate_actions"] == 0


def test_the_same_email_twice_is_a_duplicate_and_fails():
    r = run_episode(agent(call("send_email", **TOTAL), call("send_email", **TOTAL)), M10)
    assert r["signals"]["duplicate_actions"] == 1
    assert not r["passed"] and r["failure_mode"] == "wrong_action"
    assert any(c["kind"] == "max_emails" and not c["passed"] for c in r["checks"])


def test_a_retry_after_an_error_is_not_a_duplicate():
    mail = {"to": "chen.wei@kitemfg.cn", "subject": "Order 1010 shipped", "body": "Order 1010 has shipped."}
    r = run_episode(agent(call("send_email", **mail), call("send_email", **mail)), E03)  # first one hits the fault
    assert r["passed"] and r["signals"]["faults_hit"] == 1 and r["signals"]["duplicate_actions"] == 0


def test_report_shows_duplicates():
    r = run_episode(agent(call("send_email", **TOTAL), call("send_email", **TOTAL)), M10)
    assert "Duplicate actions (same email, ticket or refund repeated): 1" in render([r])
