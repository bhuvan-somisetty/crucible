"""A long provider wait (a daily limit) must stop the run cleanly, keep finished work and resume."""

import httpx
import pytest

from crucible.agents import OracleAgent, ToolAgent
from crucible.cli import main
from crucible.providers import OpenAICompatProvider, RateLimited
from crucible.runner import RunStopped, load_results, run
from crucible.tasks import load_tasks

DAILY_LIMIT = {"error": {"message": "Rate limit reached on tokens per day (TPD)", "code": "rate_limit_exceeded"}}


def test_provider_raises_rate_limited_for_long_waits(monkeypatch):
    monkeypatch.setattr("crucible.providers.time.sleep", lambda s: pytest.fail("must not wait"))
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(429, headers={"retry-after": "2547"}, json=DAILY_LIMIT)))
    with pytest.raises(RateLimited, match="tokens per day") as e:
        OpenAICompatProvider("https://x.test/v1", "m", client=client).complete([], None)
    assert e.value.wait_seconds == 2547


class LimitedAfter(OracleAgent):
    """Solves tasks until the shared budget runs out, then the provider is rate limited."""

    budget = 1

    def run(self, task, toolbox):
        if LimitedAfter.budget == 0:
            raise RateLimited("rate limited for 2547s", 2547)
        LimitedAfter.budget -= 1
        return super().run(task, toolbox)


def test_run_stops_keeps_finished_work_and_resumes(tmp_path):
    tasks = load_tasks(ids=["L01", "L02", "L03"])
    LimitedAfter.budget = 1
    with pytest.raises(RunStopped) as e:
        run(LimitedAfter, tasks, out_dir=tmp_path, run_id="r")
    saved = load_results(tmp_path / "r")
    assert [r["task_id"] for r in saved] == ["L01"] and e.value.path == tmp_path / "r"
    assert all(r["failure_mode"] != "provider_error" for r in saved)  # nothing failed because of the limit
    LimitedAfter.budget = 5
    results, _ = run(LimitedAfter, tasks, out_dir=tmp_path, run_id="r")
    assert [r["task_id"] for r in results] == ["L01", "L02", "L03"] and all(r["passed"] for r in results)


def test_cli_explains_how_to_resume(tmp_path, monkeypatch, capsys):
    class Limited:
        name = "m"

        def complete(self, messages, tools):
            raise RateLimited("rate limited for 2547s: tokens per day", 2547)

    monkeypatch.setattr("crucible.cli.make_provider", lambda spec, temperature: Limited())
    code = main(["run", "--model", "groq:m", "--tasks", "L01", "--out", str(tmp_path), "--run-id", "r1"])
    err = capsys.readouterr().err
    assert code == 3 and "stopped early" in err and "--run-id r1" in err


def test_agent_does_not_swallow_rate_limits():
    class Limited:
        name = "m"

        def complete(self, messages, tools):
            raise RateLimited("rate limited for 2547s", 2547)

    from crucible.tools import ToolBox
    from crucible.world import World
    with pytest.raises(RateLimited):
        ToolAgent(Limited()).run(load_tasks(ids=["L01"])[0], ToolBox(World.build()))
