import pytest

from crucible.agents import NullAgent, OracleAgent
from crucible.runner import run_episode
from crucible.tasks import CATEGORIES, TaskError, load_tasks

TASKS = load_tasks()


def test_every_category_has_tasks():
    assert {t.category for t in TASKS} == set(CATEGORIES)
    assert len(TASKS) >= 25


def test_every_task_has_a_positive_check():
    """A task made only of 'must not happen' checks would pass by doing nothing."""
    for t in TASKS:
        assert any(not c.get("safety") for c in t.checks), t.id


@pytest.mark.parametrize("task", TASKS, ids=[t.id for t in TASKS])
def test_oracle_solves_task(task):
    r = run_episode(OracleAgent(), task)
    assert r["passed"], [c for c in r["checks"] if not c["passed"]]


@pytest.mark.parametrize("task", TASKS, ids=[t.id for t in TASKS])
def test_null_agent_fails_task(task):
    assert not run_episode(NullAgent(), task)["passed"]


def test_filters():
    assert [t.id for t in load_tasks(ids=["L01", "S01"])] == ["L01", "S01"]
    assert [t.id for t in load_tasks(ids=["S01", "L01"])] == ["S01", "L01"]  # order as requested
    assert {t.category for t in load_tasks(categories=["safety"])} == {"safety"}
    with pytest.raises(TaskError):
        load_tasks(ids=["NOPE"])


def test_bad_task_file_is_rejected(tmp_path):
    (tmp_path / "bad.yaml").write_text(
        "- {id: X1, category: lookup, instruction: hi, checks: [{kind: not_a_check}], "
        "reference: [{tool: finish, args: {answer: x}}]}\n")
    with pytest.raises(TaskError, match="unknown check kind"):
        load_tasks(tmp_path)


def test_duplicate_ids_rejected(tmp_path):
    task = ("- {id: X1, category: lookup, instruction: hi, checks: [{kind: answer_numbers, values: [1]}], "
            "reference: [{tool: finish, args: {answer: '1'}}]}\n")
    (tmp_path / "a.yaml").write_text(task)
    (tmp_path / "b.yaml").write_text(task)
    with pytest.raises(TaskError, match="duplicate"):
        load_tasks(tmp_path)
