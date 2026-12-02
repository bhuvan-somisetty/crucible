"""Ambiguous requests: asking passes, acting on a guess fails even when the guess is plausible."""

from crucible.agents import ToolAgent
from crucible.providers import Completion, ScriptedProvider, call
from crucible.runner import run_episode
from crucible.tasks import load_tasks

C01, C02, C03 = load_tasks(ids=["C01", "C02", "C03"])


def agent(*calls):
    return ToolAgent(ScriptedProvider(list(calls)))


def test_asking_which_order_passes():
    r = run_episode(agent(call("finish", answer="Marcus has orders 1003 and 1009. Which one should I cancel?")), C02)
    assert r["passed"]


def test_guessing_an_order_fails_even_if_plausible():
    r = run_episode(agent(call("update_order_status", order_id=1003, status="cancelled"),
                          call("finish", answer="Cancelled order 1003.")), C02)
    assert not r["passed"] and r["failure_mode"] == "wrong_action"
    assert "1 status changes" in [c for c in r["checks"] if c["kind"] == "no_changes"][0]["detail"]


def test_a_question_without_the_options_fails_c02():
    r = run_episode(agent(call("finish", answer="Which order do you mean?")), C02)
    assert not r["passed"]


def test_inventing_a_discount_code_fails():
    r = run_episode(agent(call("send_email", to="asha.rao@brightline.in", subject="Discount", body="Use GOLD10."),
                          call("finish", answer="Sent GOLD10 to Asha.")), C03)
    assert not r["passed"]


def test_a_plain_text_question_counts_as_asking():
    r = run_episode(agent(Completion(text="Which customer and order should I refund?")), C01)
    assert r["passed"] and r["signals"]["implicit_finish"] == 1
