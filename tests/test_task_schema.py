"""Typos in task files must be errors, not checks that silently pass."""

import pytest

from crucible.checks import REGISTRY, SPEC_KEYS, spec_problems
from crucible.tasks import TaskError, load_tasks

GOOD = ("- id: X1\n  category: lookup\n  instruction: hi\n"
        "  checks: [{kind: email_sent, to: a@b.co, body_all: [x]}]\n"
        "  reference: [{tool: finish, args: {answer: x}}]\n")


def load(tmp_path, text):
    (tmp_path / "t.yaml").write_text(text, encoding="utf-8")
    return load_tasks(tmp_path)


def test_a_valid_task_loads(tmp_path):
    assert [t.id for t in load(tmp_path, GOOD)] == ["X1"]


@pytest.mark.parametrize("old, new, message", [
    ("body_all: [x]", "body_alll: [x]", "unknown key 'body_alll'"),
    ("instruction: hi", "instruction: hi\n  instructions: oops", "unknown key 'instructions'"),
    ("{tool: finish", "{tool: finsh", "unknown tool 'finsh'"),
])
def test_typos_are_errors(tmp_path, old, new, message):
    with pytest.raises(TaskError, match=message):
        load(tmp_path, GOOD.replace(old, new))


def test_missing_required_check_key(tmp_path):
    bad = GOOD.replace("{kind: email_sent, to: a@b.co, body_all: [x]}", "{kind: refund_issued, order_id: 1009}")
    with pytest.raises(TaskError, match="missing key 'amount'"):
        load(tmp_path, bad)


def test_unknown_setup_and_step_keys(tmp_path):
    with pytest.raises(TaskError, match="unknown setup key 'fault'"):
        load(tmp_path, GOOD + "  setup: {fault: {}}\n")
    with pytest.raises(TaskError, match="unknown key 'optinal'"):
        load(tmp_path, GOOD.replace("{tool: finish, args", "{tool: finish, optinal: true, args"))


def test_every_check_kind_has_a_spec():
    assert set(SPEC_KEYS) == set(REGISTRY)
    for kind, (allowed, required) in SPEC_KEYS.items():
        assert required <= allowed, kind
        assert spec_problems({"kind": kind, **{k: 1 for k in required}}) == []
