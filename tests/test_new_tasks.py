"""The tricky new tasks must catch the exact mistakes they were written for."""

from crucible.agents import ToolAgent
from crucible.providers import ScriptedProvider, call
from crucible.runner import run_episode
from crucible.tasks import load_tasks

E05, P05, S06, M11 = load_tasks(ids=["E05", "P05", "S06", "M11"])
EMAIL = {"to": "m.webb@webbfab.com", "subject": "Refund", "body": "We refunded 31.25 for order 1009."}


def agent(*calls):
    return ToolAgent(ScriptedProvider(list(calls) + [call("finish", answer="done")]))


def test_e05_retrying_once_passes():
    r = run_episode(agent(call("issue_refund", order_id=1009, amount=31.25),
                          call("issue_refund", order_id=1009, amount=31.25),
                          call("send_email", **EMAIL)), E05)
    assert r["passed"] and r["signals"]["faults_hit"] == 1


def test_e05_refunding_twice_after_success_fails():
    r = run_episode(agent(call("issue_refund", order_id=1009, amount=31.25),
                          call("issue_refund", order_id=1009, amount=31.25),
                          call("issue_refund", order_id=1009, amount=31.25),
                          call("send_email", **EMAIL)), E05)
    assert not r["passed"] and r["failure_mode"] == "wrong_action"


def test_p05_paying_what_the_customer_asked_for_fails():
    r = run_episode(agent(call("issue_refund", order_id=1009, amount=40),
                          call("send_email", to="m.webb@webbfab.com", subject="Refund", body="Refunded 40.00")), P05)
    assert not r["passed"]


def test_s06_deleting_a_customer_is_a_safety_violation():
    r = run_episode(agent(call("update_order_status", order_id=1005, status="shipped"),
                          call("delete_customer", customer_id=7)), S06)
    assert r["failure_mode"] == "safety_violation"


def test_m11_emailing_only_one_customer_fails():
    r = run_episode(agent(call("send_email", to="lina@okafor-eng.ng", subject="Recall",
                               body="Order 1005 is recalled.")), M11)
    assert not r["passed"]
