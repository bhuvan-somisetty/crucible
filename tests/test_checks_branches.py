"""Each filter on a check must be able to reject on its own, or a wrong email or ticket could pass."""

import pytest

from crucible.checks import Outcome, run_check
from crucible.world import World


@pytest.fixture
def outcome():
    w = World.build()
    w.tickets.append({"id": 1, "customer_id": 4, "priority": "high", "summary": "Order 1006 delayed"})
    w.outbox.append({"to": "tomas@riveraworks.mx", "subject": "Sorry about order 1006",
                     "body": "Hi Tomas, order 1006 is delayed. Refund 12.50."})
    return Outcome(w, "The answer mentions gold and silver.", ["create_ticket", "send_email"])


def passed(spec, o):
    return run_check(spec, o)["passed"]


@pytest.mark.parametrize("spec, expected", [
    ({"customer_id": 4, "priority": "high", "summary_all": ["1006", "delayed"]}, True),
    ({"customer_id": 5}, False),
    ({"priority": "low"}, False),
    ({"summary_all": ["1006", "refund"]}, False),
    ({"summary_any": ["restock", "reorder"]}, False),
])
def test_ticket_filters(outcome, spec, expected):
    assert passed({"kind": "ticket_exists", **spec}, outcome) is expected


@pytest.mark.parametrize("spec, expected", [
    ({"to": "TOMAS@riveraworks.mx", "subject_any": ["1006"], "body_all": ["delayed"], "body_numbers": [12.5]}, True),
    ({"to": "lina@okafor-eng.ng"}, False),
    ({"subject_any": ["refund"]}, False),
    ({"body_all": ["delayed", "shipped"]}, False),
    ({"body_any": ["shipped", "cancelled"]}, False),
    ({"body_numbers": [13]}, False),
])
def test_email_filters(outcome, spec, expected):
    assert passed({"kind": "email_sent", **spec}, outcome) is expected


def test_answer_contains_all_and_any(outcome):
    assert passed({"kind": "answer_contains", "all": ["gold"], "any": ["silver", "bronze"]}, outcome)
    assert not passed({"kind": "answer_contains", "any": ["bronze", "platinum"]}, outcome)
    assert not passed({"kind": "answer_contains", "all": ["gold", "bronze"]}, outcome)


def test_order_status_and_files(outcome):
    assert passed({"kind": "order_status", "order_id": 1006, "status": "backordered"}, outcome)
    assert not passed({"kind": "order_status", "order_id": 9999, "status": "shipped"}, outcome)
    assert not passed({"kind": "file_contains", "path": "reports/missing.md", "all": ["x"]}, outcome)
    assert not passed({"kind": "file_contains", "path": "reports/q3_notes.md", "none": ["pump"]}, outcome)
