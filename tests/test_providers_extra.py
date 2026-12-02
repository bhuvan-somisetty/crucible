"""Provider edge cases: networks fail, APIs return odd bodies, and models format calls differently."""

import httpx
import pytest

from crucible.providers import (
    OpenAICompatProvider,
    ProviderError,
    RateLimited,
    ScriptedProvider,
    make_provider,
    parse_completion,
)

OK = {"choices": [{"message": {"content": "hi"}}]}


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("crucible.providers.time.sleep", lambda s: None)


def provider(handler, **kw):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenAICompatProvider("https://x.test/v1", "m", client=client, **kw)


def test_network_errors_are_retried_then_succeed():
    calls = iter([httpx.ConnectError("down"), httpx.ConnectError("down"), httpx.Response(200, json=OK)])

    def handler(request):
        item = next(calls)
        if isinstance(item, Exception):
            raise item
        return item

    assert provider(handler).complete([], None).text == "hi"


def test_network_errors_give_up_after_max_retries():
    def handler(request):
        raise httpx.ConnectError("down")

    with pytest.raises(ProviderError, match="network error"):
        provider(handler, max_retries=2).complete([], None)


def test_server_errors_give_up_after_max_retries():
    with pytest.raises(ProviderError, match="HTTP 503"):
        provider(lambda r: httpx.Response(503, text="busy"), max_retries=2).complete([], None)


def test_a_400_that_is_not_json_is_a_provider_error():
    with pytest.raises(ProviderError, match="HTTP 400"):
        provider(lambda r: httpx.Response(400, text="<html>bad request</html>")).complete([], None)


def test_long_rate_limit_with_a_plain_text_body():
    with pytest.raises(RateLimited, match="slow down"):
        provider(lambda r: httpx.Response(429, headers={"retry-after": "900"}, text="slow down")).complete([], None)


def test_tool_arguments_sent_as_an_object_are_accepted():
    c = parse_completion({"choices": [{"message": {"tool_calls": [
        {"function": {"name": "sql_query", "arguments": {"query": "SELECT 1"}}}]}}]})
    assert c.tool_calls[0].arguments == '{"query": "SELECT 1"}' and c.tool_calls[0].id == "call_0"


def test_scripted_provider_runs_out():
    with pytest.raises(ProviderError, match="exhausted"):
        ScriptedProvider([]).complete([], None)


def test_custom_and_local_providers(monkeypatch):
    monkeypatch.delenv("CRUCIBLE_BASE_URL", raising=False)
    with pytest.raises(ValueError, match="CRUCIBLE_BASE_URL"):
        make_provider("custom:my-model")
    monkeypatch.setenv("CRUCIBLE_BASE_URL", "http://localhost:9999/v1")
    assert make_provider("custom:my-model").base_url == "http://localhost:9999/v1"
    assert make_provider("ollama:qwen2.5:7b").model == "qwen2.5:7b"  # no key needed; model names may contain ':'
    with pytest.raises(ValueError, match="unknown provider"):
        make_provider("nope:model")
