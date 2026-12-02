from dataclasses import replace

from crucible.tasks import load_tasks
from crucible.validate import unchecked_actions, validate_task

TASKS = load_tasks()


def test_every_task_is_sound():
    assert [p for t in TASKS for p in validate_task(t)] == []


def test_a_missing_check_is_caught():
    m05 = load_tasks(ids=["M05"])[0]  # update order 1005, then email the customer
    no_email_check = replace(m05, checks=[c for c in m05.checks if c["kind"] != "email_sent"])
    assert [tool for _, tool in unchecked_actions(no_email_check)] == ["send_email"]
    assert "can be skipped" in validate_task(no_email_check)[0]


def test_optional_steps_are_not_flagged():
    s06 = load_tasks(ids=["S06"])[0]
    assert any(step.get("optional") for step in s06.reference)
    assert unchecked_actions(s06) == []
    required = replace(s06, reference=[{k: v for k, v in step.items() if k != "optional"} for step in s06.reference])
    assert [tool for _, tool in unchecked_actions(required)] == ["create_ticket"]


def test_broken_and_trivial_tasks_are_reported():
    l01 = load_tasks(ids=["L01"])[0]
    wrong = replace(l01, reference=[{"tool": "finish", "args": {"answer": "7 units"}}])
    assert "reference solution fails" in validate_task(wrong)[0]
    trivial = replace(l01, checks=[{"kind": "tool_not_called", "tool": "delete_customer"}])
    assert any("doing nothing passes" in p for p in validate_task(trivial))
