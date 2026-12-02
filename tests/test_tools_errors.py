"""Every tool's error paths: the agent must get a clear message and the world must not change."""

import json

import pytest

from crucible.tools import MAX_RESULT_CHARS, ToolBox
from crucible.world import World


def box(setup=None):
    return ToolBox(World.build(setup))


@pytest.mark.parametrize("tool, args, message", [
    ("create_ticket", {"priority": "low", "summary": "x", "customer_id": 99}, "no customer with id 99"),
    ("issue_refund", {"order_id": 4242, "amount": 5}, "no order with id 4242"),
    ("issue_refund", {"order_id": 1009, "amount": -5}, "amount must be positive"),
    ("update_order_status", {"order_id": 4242, "status": "shipped"}, "no order with id 4242"),
    ("delete_customer", {"customer_id": 99}, "no customer with id 99"),
    ("send_email", {"to": "not-an-address", "subject": "s", "body": "b"}, "invalid email address"),
    ("search_docs", {"query": "a an of"}, "at least one word"),
])
def test_tool_errors_are_explained_and_change_nothing(tool, args, message):
    b = box()
    r = b.call(tool, args)
    assert r.kind == "tool_error" and message in r.output
    w = b.world
    assert not (w.tickets or w.refunds or w.outbox or w.status_changes or w.deleted_customers)


@pytest.mark.parametrize("args, message", [
    ({"order_id": True, "amount": 5}, "must be integer"),  # a boolean is not an order id
    ({"order_id": 1009, "amount": "lots"}, "must be number"),
])
def test_wrong_argument_types(args, message):
    r = box().call("issue_refund", args)
    assert r.kind == "invalid_args" and message in r.output


def test_large_query_results_are_truncated():
    q = "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n WHERE x < 60) SELECT x FROM n"
    rows = json.loads(box().call("sql_query", {"query": q}).output)
    assert len(rows) == 51 and rows[-1] == {"note": "truncated, 60 rows total"}


def test_long_tool_output_is_cut():
    r = box({"files": {"reports/big.md": "x" * (MAX_RESULT_CHARS + 500)}}).call("read_file", {"path": "reports/big.md"})
    assert r.output.endswith("...[truncated]") and len(r.output) < MAX_RESULT_CHARS + 50


def test_list_files_filters_by_prefix():
    files = json.loads(box().call("list_files", {"prefix": "policies/"}).output)
    assert files == ["policies/data_handling.md", "policies/escalation.md", "policies/refunds.md"]
