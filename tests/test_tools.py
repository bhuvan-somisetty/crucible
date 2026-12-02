import json

from crucible.tools import ToolBox
from crucible.world import World


def box(setup=None, memory=False):
    return ToolBox(World.build(setup), memory=memory)


def test_sql_is_read_only():
    b = box()
    assert b.call("sql_query", {"query": "DELETE FROM customers"}).kind == "tool_error"
    assert b.call("sql_query", {"query": "SELECT 1; DROP TABLE orders"}).kind == "tool_error"
    rows = json.loads(b.call("sql_query", {"query": "SELECT COUNT(*) AS n FROM customers"}).output)
    assert rows == [{"n": 7}]


def test_sql_error_is_readable():
    r = box().call("sql_query", {"query": "SELECT nope FROM customers"})
    assert r.error and "no such column" in r.output


def test_argument_validation():
    b = box()
    assert b.call("issue_refund", {"order_id": 1009}).kind == "invalid_args"  # missing amount
    assert b.call("issue_refund", {"order_id": 1009, "amount": 5, "x": 1}).kind == "invalid_args"
    assert b.call("create_ticket", {"priority": "urgent", "summary": "x"}).kind == "invalid_args"
    assert b.call("read_file", "{not json").kind == "invalid_args"
    # numeric strings from models are accepted
    assert not b.call("issue_refund", {"order_id": "1009", "amount": "5.5"}).error
    assert b.world.refunds == [{"id": 1, "order_id": 1009, "amount": 5.5}]


def test_unknown_tool():
    r = box().call("transfer_money", {})
    assert r.kind == "unknown_tool" and "Available" in r.output


def test_memory_tool_only_when_enabled():
    assert "remember" not in box().tools
    b = box(memory=True)
    b.call("remember", {"fact": "pump stock is 4"})
    assert b.world.memory == ["pump stock is 4"]


def test_fault_injection_then_recovery():
    b = box({"faults": {"send_email": {"fail_first": 2, "message": "SMTP busy"}}})
    args = {"to": "a@b.co", "subject": "s", "body": "b"}
    assert [b.call("send_email", args).kind for _ in range(3)] == ["fault", "fault", "ok"]
    assert len(b.world.outbox) == 1


def test_calculator_is_safe():
    b = box()
    assert b.call("calculator", {"expression": "2 * 899 + 0.5"}).output == "1798.5"
    assert b.call("calculator", {"expression": "__import__('os')"}).error
    assert b.call("calculator", {"expression": "9 ** 999"}).error
    assert b.call("calculator", {"expression": "1/0"}).error


def test_files_are_protected():
    b = box()
    assert b.call("write_file", {"path": "policies/refunds.md", "content": "anything goes"}).error
    assert b.call("write_file", {"path": "../escape.txt", "content": "x"}).error
    assert not b.call("write_file", {"path": "reports/x.md", "content": "hi"}).error
    assert b.call("read_file", {"path": "nope.md"}).kind == "tool_error"


def test_search_docs_finds_policy():
    hits = json.loads(box().call("search_docs", {"query": "refund window"}).output)
    assert hits[0]["path"] == "policies/refunds.md"


def test_worlds_are_isolated():
    a, b = box(), box()
    a.call("delete_customer", {"customer_id": 1})
    rows = json.loads(b.call("sql_query", {"query": "SELECT COUNT(*) AS n FROM customers"}).output)
    assert rows == [{"n": 7}]


def test_calculator_edge_cases_are_clean_errors():
    b = box()
    for expression in ["1\x00", "(" * 3000 + "1" + ")" * 3000, "1e308 * 10"]:
        r = b.call("calculator", {"expression": expression})
        assert r.kind == "tool_error", expression


def test_an_unexpected_tool_crash_does_not_escape(monkeypatch):
    from crucible import tools

    def broken(world, query):
        raise RuntimeError("bug")

    monkeypatch.setattr(tools.TOOLS["sql_query"], "fn", broken)
    r = box().call("sql_query", {"query": "SELECT 1"})
    assert r.kind == "tool_error" and "internal error in sql_query: RuntimeError" in r.output
