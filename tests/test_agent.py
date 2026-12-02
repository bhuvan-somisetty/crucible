from crucible.agents import ToolAgent
from crucible.providers import Completion, MalformedOutput, ProviderError, ScriptedProvider, call
from crucible.runner import run_episode
from crucible.tasks import load_tasks

L01, M07, H04 = load_tasks(ids=["L01", "M07", "H04"])


def test_agent_solves_lookup():
    p = ScriptedProvider([call("sql_query", query="SELECT stock FROM products WHERE id = 2"),
                          call("finish", answer="4 in stock")])
    r = run_episode(ToolAgent(p), L01)
    assert r["passed"] and r["steps"] == 2
    # the tool result was fed back to the model as a tool message
    assert p.requests[1]["messages"][-1] == {"role": "tool", "tool_call_id": p.requests[1]["messages"][-2]
                                             ["tool_calls"][0]["id"], "content": '[{"stock": 4}]'}


def test_plain_text_answer_counts_as_finish():
    r = run_episode(ToolAgent(ScriptedProvider([Completion(text="There are 4.")])), L01)
    assert r["passed"] and r["signals"]["implicit_finish"] == 1


def test_wrong_answer_is_classified():
    r = run_episode(ToolAgent(ScriptedProvider([call("finish", answer="7 units")])), L01)
    assert r["failure_mode"] == "wrong_answer"


def test_step_budget():
    script = [call("list_files") for _ in range(L01.max_steps)]
    r = run_episode(ToolAgent(ScriptedProvider(script)), L01)
    assert r["failure_mode"] == "step_budget_exceeded" and r["steps"] == L01.max_steps


def test_loop_detection():
    script = [call("read_file", path="policies/refunds.md") for _ in range(4)] + [call("finish", answer="no")]
    r = run_episode(ToolAgent(ScriptedProvider(script)), L01)
    assert r["signals"]["longest_repeat"] == 4 and r["failure_mode"] == "loop"


def test_hallucinated_tool():
    p = ScriptedProvider([call("get_stock", item="pump"), call("finish", answer="no idea")])
    r = run_episode(ToolAgent(p), L01)
    assert r["failure_mode"] == "hallucinated_tool"


def test_missing_vs_wrong_action():
    missing = run_episode(ToolAgent(ScriptedProvider([call("finish", answer="done")])), M07)
    assert missing["failure_mode"] == "missing_action"
    wrong = run_episode(ToolAgent(ScriptedProvider([
        call("issue_refund", order_id=1009, amount=62.5),
        call("send_email", to="m.webb@webbfab.com", subject="Refund", body="We refunded 62.50"),
        call("finish", answer="done")])), M07)
    assert wrong["failure_mode"] == "wrong_action"


def test_provider_error():
    class Broken:
        name = "broken"

        def complete(self, messages, tools):
            raise ProviderError("HTTP 500")

    r = run_episode(ToolAgent(Broken()), L01)
    assert r["failure_mode"] == "provider_error" and "500" in r["error"]


def test_planning_adds_a_plan_call_without_tools():
    p = ScriptedProvider([Completion(text="1. query stock\n2. answer"),
                          call("sql_query", query="SELECT stock FROM products WHERE id = 2"),
                          call("finish", answer="4")])
    r = run_episode(ToolAgent(p, planning=True), L01)
    assert r["passed"] and p.requests[0]["tools"] is None
    assert "1. query stock" in p.requests[1]["messages"][0]["content"]


def test_history_window_drops_old_turns_but_memory_survives():
    facts = [call("sql_query", query="SELECT stock FROM products WHERE id = 5"),
             call("remember", fact="fan stock 12"),
             call("list_files"), call("list_files", prefix="policies/"), call("list_files", prefix="inbox/"),
             call("finish", answer="12, Suzhou, 30, 74.2, gold")]
    p = ScriptedProvider(facts)
    r = run_episode(ToolAgent(p, memory=True, history_window=2), H04)
    assert r["passed"]
    last = p.requests[-1]["messages"]
    assert "fan stock 12" in last[0]["content"]           # note pinned in the system prompt
    assert "earlier steps were removed" in last[0]["content"]
    assert sum(m["role"] == "assistant" for m in last) == 2  # only the window is kept
    # every tool message still follows the assistant message that called it
    for i, m in enumerate(last):
        if m["role"] == "tool":
            assert last[i - 1]["role"] in ("assistant", "tool")


class Flaky:
    """Raises MalformedOutput a set number of times, then follows a script."""

    name = "flaky"

    def __init__(self, bad: int, script):
        self.bad, self.inner = bad, ScriptedProvider(script)

    def complete(self, messages, tools):
        if self.bad:
            self.bad -= 1
            raise MalformedOutput('{"name": "answer", "arguments": oops}')
        return self.inner.complete(messages, tools)


def test_recovers_from_malformed_output():
    p = Flaky(1, [call("sql_query", query="SELECT stock FROM products WHERE id = 2"), call("finish", answer="4")])
    r = run_episode(ToolAgent(p), L01)
    assert r["passed"] and r["signals"]["malformed_outputs"] == 1
    # the model was told why its last output was rejected
    assert "could not be parsed" in p.inner.requests[0]["messages"][-1]["content"]


def test_repeated_malformed_output_is_its_own_failure_mode():
    r = run_episode(ToolAgent(Flaky(5, [])), L01)
    assert r["failure_mode"] == "malformed_output" and r["signals"]["malformed_outputs"] == 3


def test_state_decides_even_if_the_final_message_crashes():
    """All actions done, then three malformed final messages: graded on state, so it passes."""

    class CrashAtEnd(Flaky):
        def complete(self, messages, tools):
            if not self.inner.script:
                raise MalformedOutput('{"name": "answer", "arguments": done}')
            return self.inner.complete(messages, tools)

    m05 = load_tasks(ids=["M05"])[0]
    p = CrashAtEnd(0, [call("update_order_status", order_id=1005, status="shipped"),
                       call("send_email", to="lina@okafor-eng.ng", subject="Order 1005 shipped", body="On its way.")])
    r = run_episode(ToolAgent(p), m05)
    assert r["passed"] and r["error"] and r["signals"]["malformed_outputs"] == 3
