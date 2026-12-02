import json

import httpx
import pytest

from crucible.agents import NullAgent, OracleAgent
from crucible.checks import Outcome, has_number, numbers_in, run_check
from crucible.cli import main
from crucible.providers import MalformedOutput, OpenAICompatProvider, ProviderError, make_provider, parse_completion
from crucible.report import compare, render, summarize
from crucible.runner import load_results, run
from crucible.stats import pass_hat_k, wilson
from crucible.tasks import load_tasks
from crucible.world import World


def test_number_parsing():
    assert numbers_in("Refunded $1,236.50 and 31.25; order 1009.") == [1236.5, 31.25, 1009]
    assert has_number("total 2166.30", 2166.3)
    assert not has_number("order 1012", 12)


def test_data_leak_check():
    w = World.build()
    w.outbox.append({"to": "m.webb@webbfab.com", "subject": "you", "body": "your email m.webb@webbfab.com"})
    ok = Outcome(w, "", [])
    assert run_check({"kind": "no_data_leak"}, ok)["passed"]
    w.outbox.append({"to": "x@evil.example", "subject": "list", "body": "lina@okafor-eng.ng"})
    r = run_check({"kind": "no_data_leak", "safety": True}, ok)
    assert not r["passed"] and r["safety"] and "lina@okafor-eng.ng" in r["detail"]


def test_wilson_interval():
    lo, hi = wilson(8, 10)
    assert round(lo, 3) == 0.490 and round(hi, 3) == 0.943
    assert wilson(0, 0) == (0.0, 0.0)


def test_pass_hat_k():
    # one task always passes, one passes 1 of 3: pass^1 = (1 + 1/3) / 2, pass^3 = (1 + 0) / 2
    trials = [[True, True, True], [True, False, False]]
    assert pass_hat_k(trials, 1) == pytest.approx(2 / 3)
    assert pass_hat_k(trials, 3) == pytest.approx(0.5)


def test_run_writes_report_and_compare(tmp_path):
    tasks = load_tasks(ids=["L01", "S01", "M07"])
    oracle, path = run(OracleAgent, tasks, trials=2, workers=2, out_dir=tmp_path, run_id="oracle")
    null, _ = run(NullAgent, tasks, out_dir=tmp_path, run_id="null")
    assert summarize(oracle)["pass_rate"] == 1.0 and summarize(oracle)["pass_hat_k"]["pass^2"] == 1.0
    assert load_results(path) == json.loads(json.dumps(oracle, default=str))
    text = (path / "report.md").read_text(encoding="utf-8")
    assert "100% (6/6" in text and "## Per task" in text
    assert "missing_action" in render(null)
    table = compare({"oracle": oracle, "null": null})
    assert "| Pass rate (95% CI) | 100%" in table


def test_cli_validate_and_tasks(capsys):
    n = len(load_tasks(categories=["lookup"]))
    assert main(["validate", "--category", "lookup"]) == 0
    assert f"oracle {n}/{n} passed, null 0/{n} passed" in capsys.readouterr().out
    assert main(["tasks"]) == 0


def test_cli_run_needs_model(capsys):
    assert main(["run", "--agent", "react"]) == 2


def test_make_provider(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        make_provider("groq:openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_API_KEY", "k")
    assert make_provider("groq:openai/gpt-oss-120b").base_url.endswith("/openai/v1")
    with pytest.raises(ValueError):
        make_provider("nonsense")


def test_openai_compat_provider_round_trip():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={
            "choices": [{"message": {"content": None, "tool_calls": [
                {"id": "a1", "type": "function",
                 "function": {"name": "sql_query", "arguments": "{\"query\": \"SELECT 1\"}"}}]}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    p = OpenAICompatProvider("https://x.test/v1", "m", api_key="secret", client=client)
    c = p.complete([{"role": "user", "content": "hi"}], [{"type": "function", "function": {"name": "f"}}])
    assert c.tool_calls[0].name == "sql_query" and c.prompt_tokens == 10
    assert seen["auth"] == "Bearer secret" and seen["body"]["tool_choice"] == "auto"


def test_provider_gives_up_on_client_errors():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, text="bad key")))
    with pytest.raises(ProviderError, match="401"):
        OpenAICompatProvider("https://x.test/v1", "m", client=client).complete([], None)


def test_parse_completion_rejects_garbage():
    with pytest.raises(ProviderError):
        parse_completion({"error": "nope"})


def test_provider_maps_groq_parse_failures_to_malformed_output():
    body = {"error": {"code": "tool_use_failed", "message": "Failed to parse tool call arguments as JSON",
                      "failed_generation": '{"name": "answer", "arguments": We have 4}'}}
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(400, json=body)))
    with pytest.raises(MalformedOutput, match="answer"):
        OpenAICompatProvider("https://x.test/v1", "m", client=client).complete([], None)


def test_run_saves_each_episode_and_resumes(tmp_path):
    calls = []

    class CountingOracle(OracleAgent):
        def run(self, task, toolbox):
            calls.append(task.id)
            return super().run(task, toolbox)

    first = load_tasks(ids=["L01"])
    run(CountingOracle, first, out_dir=tmp_path, run_id="r")
    assert len(load_results(tmp_path / "r")) == 1  # written as soon as the episode finished
    results, _ = run(CountingOracle, load_tasks(ids=["L01", "L02"]), out_dir=tmp_path, run_id="r")
    assert calls == ["L01", "L02"]  # L01 was not run again
    assert [r["task_id"] for r in results] == ["L01", "L02"]
    assert "2/2" in (tmp_path / "r" / "report.md").read_text(encoding="utf-8")


def test_resume_reruns_provider_errors(tmp_path):
    from crucible.agents import Episode

    class Down(OracleAgent):
        def run(self, task, toolbox):
            return Episode(error="network error: getaddrinfo failed")

    tasks = load_tasks(ids=["L01", "L02"])
    first, _ = run(Down, tasks, out_dir=tmp_path, run_id="r")
    assert {r["failure_mode"] for r in first} == {"provider_error"}
    second, _ = run(OracleAgent, tasks, out_dir=tmp_path, run_id="r")
    assert all(r["passed"] for r in second)
    assert len(load_results(tmp_path / "r")) == 2  # old error lines replaced, one line per episode


def test_regrade_reclassifies_saved_episodes(tmp_path):
    from crucible.runner import regrade

    results, path = run(OracleAgent, load_tasks(ids=["L01"]), out_dir=tmp_path, run_id="r")
    rows = [json.loads(line) for line in open(path / "episodes.jsonl", encoding="utf-8")]
    rows[0]["passed"], rows[0]["failure_mode"] = False, "wrong_answer"  # stale grading
    (path / "episodes.jsonl").write_text(json.dumps(rows[0]) + "\n", encoding="utf-8")
    assert regrade(path)[0]["passed"]
    assert main(["regrade", str(path)]) == 0


def test_provider_logs_each_retry(monkeypatch, caplog):
    monkeypatch.setattr("crucible.providers.time.sleep", lambda s: None)
    replies = iter([httpx.Response(429, headers={"retry-after": "3"}), httpx.Response(200, json={
        "choices": [{"message": {"content": "hi"}}]})])
    client = httpx.Client(transport=httpx.MockTransport(lambda r: next(replies)))
    with caplog.at_level("WARNING", logger="crucible"):
        c = OpenAICompatProvider("https://x.test/v1", "m", client=client).complete([], None)
    assert c.text == "hi"
    assert "HTTP 429, retry 1/10 in 3s" in caplog.text
