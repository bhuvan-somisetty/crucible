"""The pretend company: its seed data is what every task's expected numbers are computed from."""

import pytest

from crucible.tasks import TaskError, load_tasks
from crucible.world import TODAY, World


def test_seed_data_matches_the_numbers_tasks_rely_on():
    w = World.build()
    assert len(w.query("SELECT * FROM customers")) == 7
    assert len(w.query("SELECT * FROM products")) == 6
    assert len(w.query("SELECT * FROM orders")) == 11
    assert w.order_value(1007) == 1798.0 and w.order_value(1009) == 62.5 and w.order_value(1005) == 296.8
    assert w.order_value(4242) is None
    assert TODAY == "2026-12-01"


def test_setup_adds_rows_files_and_removes_files():
    w = World.build({"sql": ["INSERT INTO orders VALUES (1012, 1, 6, 2, 'delivered', '2026-11-26')"],
                     "files": {"inbox/new.txt": "hello"}, "remove_files": ["reports/q3_notes.md"]})
    assert w.order_value(1012) == 148.4
    assert w.files["inbox/new.txt"] == "hello" and "reports/q3_notes.md" not in w.files
    assert "reports/q3_notes.md" in World.build().files  # other worlds are untouched


def test_faults_are_set_up_per_tool():
    w = World.build({"faults": {"send_email": {"fail_first": 2}}})
    assert w.faults == {"send_email": 2} and "retry" in w.fault_messages["send_email"]


@pytest.mark.parametrize("text, message", [
    ("- {category: lookup, instruction: hi, checks: [], reference: [{tool: finish}]}", "missing 'id'"),
    ("- {id: X, category: cooking, instruction: hi, checks: [], reference: [{tool: finish}]}", "unknown category"),
    ("- {id: X, category: lookup, instruction: hi, checks: [], reference: [{tool: calculator}]}",
     "must end with a finish"),
])
def test_malformed_task_files(tmp_path, text, message):
    (tmp_path / "t.yaml").write_text(text, encoding="utf-8")
    with pytest.raises(TaskError, match=message):
        load_tasks(tmp_path)
