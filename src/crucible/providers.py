"""Model providers. Anything that speaks the OpenAI chat-completions API with tool
calling works: Groq, Gemini (OpenAI-compatible endpoint), OpenRouter, Cerebras,
OpenAI, or a local Ollama server. `ScriptedProvider` replays canned responses so
the agent loop can be tested without a network or an API key."""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

log = logging.getLogger("crucible")

PRESETS: dict[str, tuple[str, str | None]] = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "cerebras": ("https://api.cerebras.ai/v1", "CEREBRAS_API_KEY"),
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "ollama": ("http://localhost:11434/v1", None),
}


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON string, exactly as the model produced it


@dataclass
class Completion:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0


class ProviderError(RuntimeError):
    pass


class MalformedOutput(ProviderError):
    """The model produced output the API could not parse into a message or tool call
    (Groq returns HTTP 400 `tool_use_failed` / `output_parse_failed`). This is the model's
    failure, not an outage, so the agent gets a chance to correct itself."""

    def __init__(self, generation: str):
        super().__init__(f"malformed model output: {generation[:200]}")
        self.generation = generation


MALFORMED_CODES = {"tool_use_failed", "output_parse_failed"}


class RateLimited(ProviderError):
    """The provider asked us to wait longer than is worth waiting inside a run (for example a
    daily token limit). The run should stop and be resumed later, not fail its tasks."""

    def __init__(self, message: str, wait_seconds: float):
        super().__init__(message)
        self.wait_seconds = wait_seconds


class Provider(Protocol):
    name: str

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> Completion: ...


class OpenAICompatProvider:
    def __init__(self, base_url: str, model: str, api_key: str | None = None, temperature: float = 0.0,
                 max_retries: int = 10, timeout: float = 90.0, client: httpx.Client | None = None,
                 max_wait: float = 120.0):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.name = model
        self.temperature = temperature
        self.max_retries = max_retries
        self.max_wait = max_wait
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.client = client or httpx.Client(timeout=timeout, headers=headers)
        if client is not None and api_key:
            self.client.headers.update(headers)

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> Completion:
        body: dict[str, Any] = {"model": self.model, "messages": messages, "temperature": self.temperature}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        delay = 2.0
        for attempt in range(self.max_retries + 1):
            try:
                r = self.client.post(f"{self.base_url}/chat/completions", json=body)
            except httpx.HTTPError as e:
                if attempt == self.max_retries:
                    raise ProviderError(f"network error: {e}") from None
                reason = f"network error ({type(e).__name__})"
            else:
                if r.status_code == 200:
                    return parse_completion(r.json())
                if r.status_code == 400:
                    try:
                        err = r.json().get("error") or {}
                    except ValueError:
                        err = {}
                    if isinstance(err, dict) and err.get("code") in MALFORMED_CODES:
                        raise MalformedOutput(str(err.get("failed_generation", "")))
                if r.status_code not in (429, 500, 502, 503, 504) or attempt == self.max_retries:
                    raise ProviderError(f"HTTP {r.status_code}: {r.text[:300]}")
                retry_after = r.headers.get("retry-after")
                if retry_after and retry_after.replace(".", "", 1).isdigit():
                    if float(retry_after) > self.max_wait:
                        try:
                            detail = r.json()["error"]["message"]
                        except (ValueError, KeyError, TypeError):
                            detail = r.text[:200]
                        raise RateLimited(f"rate limited for {float(retry_after):.0f}s: {detail}", float(retry_after))
                    delay = max(delay, float(retry_after))
                reason = f"HTTP {r.status_code}"
            log.warning("%s: %s, retry %d/%d in %.0fs", self.model, reason, attempt + 1, self.max_retries,
                        min(delay, 60))
            time.sleep(min(delay, 60))
            delay *= 2
        raise ProviderError("unreachable")


def parse_completion(data: dict[str, Any]) -> Completion:
    try:
        msg = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        raise ProviderError(f"unexpected response: {json.dumps(data)[:300]}") from None
    calls = []
    for i, c in enumerate(msg.get("tool_calls") or []):
        fn = c.get("function", {})
        args = fn.get("arguments", "{}")
        calls.append(ToolCall(id=c.get("id") or f"call_{i}", name=fn.get("name", ""),
                              arguments=args if isinstance(args, str) else json.dumps(args)))
    usage = data.get("usage") or {}
    return Completion(text=msg.get("content") or "", tool_calls=calls,
                      prompt_tokens=usage.get("prompt_tokens", 0), completion_tokens=usage.get("completion_tokens", 0))


class ScriptedProvider:
    """Returns the given completions in order. Used in tests and examples."""

    name = "scripted"

    def __init__(self, script: list[Completion]):
        self.script = list(script)
        self.requests: list[dict[str, Any]] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> Completion:
        self.requests.append({"messages": [dict(m) for m in messages], "tools": tools})
        if not self.script:
            raise ProviderError("script exhausted")
        return self.script.pop(0)


def call(name: str, **args: Any) -> Completion:
    """Shorthand for a scripted completion that makes one tool call."""
    return Completion(tool_calls=[ToolCall(id=f"c{time.perf_counter_ns()}", name=name, arguments=json.dumps(args))])


def make_provider(spec: str, temperature: float = 0.0) -> OpenAICompatProvider:
    """`groq:openai/gpt-oss-120b`, `gemini:gemini-2.0-flash`, `ollama:qwen2.5:7b`, or
    `custom:<model>` with CRUCIBLE_BASE_URL and CRUCIBLE_API_KEY set."""
    if ":" not in spec:
        raise ValueError("model must look like provider:model, e.g. groq:openai/gpt-oss-120b")
    provider, model = spec.split(":", 1)
    if provider == "custom":
        base = os.environ.get("CRUCIBLE_BASE_URL")
        if not base:
            raise ValueError("set CRUCIBLE_BASE_URL for custom:<model>")
        return OpenAICompatProvider(base, model, os.environ.get("CRUCIBLE_API_KEY"), temperature)
    if provider not in PRESETS:
        raise ValueError(f"unknown provider {provider!r}; choose from {', '.join(PRESETS)} or custom")
    base, env = PRESETS[provider]
    key = os.environ.get(env) if env else None
    if env and not key:
        raise ValueError(f"set {env} to use {provider}")
    return OpenAICompatProvider(base, model, key, temperature)
