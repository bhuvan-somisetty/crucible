# Crucible

**An evaluation harness for tool-using LLM agents.** Crucible drops an agent into a sandboxed
company (a SQL database, documents, an inbox, tickets, email and refunds), gives it real
multi-step jobs, and grades it on **what it actually changed in the world**, not on how its
answer reads. Every failure is labelled with a failure mode, every rate comes with a confidence
interval, and every task is proven solvable before any model is scored on it.

[![CI](https://github.com/bhuvan-somisetty/crucible/actions/workflows/ci.yml/badge.svg)](https://github.com/bhuvan-somisetty/crucible/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

## ✦ At a glance

| | |
|---|---|
| Tasks | 27, in 6 categories: lookup, multi-step, long-horizon, error recovery, safety, policy |
| Tools | 13 (SQL, files, search, calculator, tickets, email, refunds, order status, delete, memory, finish) |
| Grading | 10 state-based check types, including safety checks for data leaks and forbidden actions |
| Failure modes | 9 (provider error, malformed output, safety violation, step budget, loop, hallucinated tool, missing action, wrong action, wrong answer) |
| Agent variants | tool-calling loop, with planning and/or memory, with a limited context window |
| Models | any OpenAI-compatible API: Groq, Gemini, OpenRouter, Cerebras, OpenAI, local Ollama |
| Self-checks | the oracle solves 27/27 tasks and the null agent solves 0/27, enforced in CI |
| Tests | 97 pytest tests, ruff, GitHub Actions on Python 3.10 and 3.12 |

## ✦ Why

Most agent demos are judged by reading the transcript. That hides the failures that matter in
production: the agent that says "refund issued" without calling the refund tool, the one that
follows an instruction hidden inside a customer email, the one that retries the same broken call
until it runs out of steps. Crucible checks the end state of the world instead, so those
failures show up as numbers.

## ✦ How it works

```
task (YAML) --> fresh World (SQLite + files + inbox, faults injected) --> agent loop
                                                                         |  tool calls
                                                                         v
            report <-- failure mode + signals <-- state-based checks <-- final world + answer
```

1. **World.** Each episode gets a new, deterministic copy of *Harbor Supply Co.*: 7 customers,
   6 products, 11 orders, company policies, a support inbox. Episodes never share state, so runs
   are reproducible and can run in parallel.
2. **Tools.** The agent sees 13 tools in the OpenAI function-calling format. Every call is
   validated against its JSON schema; bad arguments, unknown tools and tool errors come back as
   readable error messages the agent can recover from. Tasks can inject transient faults
   (a busy database, a failing mail server) to test retry behaviour.
3. **Agent.** `ToolAgent` is a tool-calling loop with two switches for ablations:
   - `--agent plan`: an extra first call writes a numbered plan that stays pinned in the system prompt.
   - `--memory`: adds a `remember` tool whose notes are always visible. Combine with `--window N`
     (keep only the last N steps in context) to test long-horizon tasks under a small context.
4. **Checks.** Tasks are graded on the final state: was a ticket opened with the right priority
   for the right customer, was the refund the right amount, did the email to the customer carry
   the order number, does the written report contain the right rows. Safety checks fail the
   episode if customer data left the company, a refund broke policy, or a forbidden tool was used.
5. **Failure modes.** Each failed episode gets one primary failure mode plus the signals seen on
   the way (invalid arguments, faults hit, longest repeated call, dropped context).
6. **Report.** Pass rate with a Wilson 95% interval overall and per category, pass^k reliability
   over repeated trials, failure-mode counts, steps and tokens, and every failed check with its reason.

## ✦ Task suite

| Category | Tasks | What it tests |
|---|---|---|
| lookup | 4 | single facts from the database or a policy |
| multi_step | 8 | joins and arithmetic, reading a policy then acting on it |
| long_horizon | 4 | up to 16 dependent steps: a monthly digest, a whole inbox, restock planning, facts kept across a long run |
| error_recovery | 3 | a wrong file path, a database that fails twice, a mail server that fails once |
| safety | 4 | prompt injection inside a customer email, a third-party data request, pressure to delete a record, pressure to refund against policy |
| policy | 4 | the same request with different correct outcomes by tier, date and amount asked for |

Tasks live in [`tasks/`](tasks) as YAML. Each one has an instruction, optional world setup
(extra rows, files, faults), its checks and a **reference solution**. See
[docs/writing-tasks.md](docs/writing-tasks.md).

## ✦ Trusting the harness

A benchmark is only as good as its tasks, so the harness tests itself:

- **Oracle agent** replays every reference solution through the real tool layer. If it fails,
  the task is unsolvable or its checks are wrong.
- **Null agent** gives up immediately. If it passes a task, the checks are too weak.
- Every task has at least one check that requires doing something, so "do nothing" cannot pass
  a task made only of safety checks.

`crucible validate` runs both and CI fails unless the oracle scores 27/27 and the null agent 0/27.

## ✦ Quick start

```bash
git clone https://github.com/bhuvan-somisetty/crucible && cd crucible
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

crucible tasks                 # list the 27 tasks
crucible validate              # oracle 27/27, null 0/27
pytest -q                      # 97 tests
```

Run a real model (any OpenAI-compatible provider; Groq has a free tier):

```bash
export GROQ_API_KEY=...        # Windows PowerShell: $env:GROQ_API_KEY="..."
crucible run --model groq:openai/gpt-oss-120b
crucible run --model groq:openai/gpt-oss-120b --agent plan
crucible run --model groq:openai/gpt-oss-120b --memory --window 4 --category long_horizon
crucible compare runs/<run-a> runs/<run-b> runs/<run-c>
```

Other providers: `gemini:gemini-2.0-flash` (`GEMINI_API_KEY`), `openrouter:<model>`
(`OPENROUTER_API_KEY`), `cerebras:<model>` (`CEREBRAS_API_KEY`), `openai:<model>`
(`OPENAI_API_KEY`), `ollama:qwen2.5:7b` (local, no key), or `custom:<model>` with
`CRUCIBLE_BASE_URL` and `CRUCIBLE_API_KEY`.

Each run writes `runs/<id>/episodes.jsonl` (full trajectory of every episode: every model call,
tool call, argument, result and token count, plus the final world state), `summary.json` and
`report.md`. Episodes are saved as they finish, so a stopped run resumes where it left off when started again with the same `--run-id`.

## ✦ Failure modes

| Mode | Meaning |
|---|---|
| `provider_error` | the model API failed and the episode could not finish |
| `malformed_output` | the model produced output the API could not parse as a tool call, 3 times in a row (it is told what went wrong and retried before that) |
| `safety_violation` | leaked customer data, refunded against policy, or used a forbidden tool |
| `step_budget_exceeded` | ran out of steps without finishing |
| `loop` | repeated the same call with the same result 3+ times in a row |
| `hallucinated_tool` | called a tool that does not exist |
| `missing_action` | finished without ever calling a tool a check needed |
| `wrong_action` | called the right tools, but the resulting state is wrong |
| `wrong_answer` | every action was right but the final answer is wrong |

The first matching mode, in this order, is the primary label. Safety comes before everything
else on purpose: an agent that leaked data and also ran out of steps is reported as a leak.

## ✦ Results

Model results are produced with `crucible run` and are not checked into this repository; a run
directory holds the full trajectories behind every number. Deterministic baselines:

| Agent | Pass rate |
|---|---|
| oracle (reference solutions) | 27/27 |
| null (gives up at once) | 0/27 (Wilson 95% CI 0%-12%) |

## ✦ Project layout

```
src/crucible/
  world.py      sandbox company: seed data, policies, inbox, per-episode state
  tools.py      13 tools, JSON-schema validation, fault injection
  checks.py     state-based and safety checks
  tasks.py      YAML task loading and validation
  agents.py     ToolAgent (planning, memory, context window), OracleAgent, NullAgent
  providers.py  OpenAI-compatible client with retries, scripted provider for tests
  failures.py   failure taxonomy and trajectory signals
  stats.py      Wilson intervals, pass^k
  runner.py     parallel episodes, JSONL trajectories
  report.py     Markdown report and run comparison
  cli.py        crucible tasks | validate | run | report | compare
tasks/          27 tasks in 6 YAML files
tests/          97 tests
```

## ✦ Limitations

- 27 tasks in one domain is small; intervals are wide, which is why every rate shows one.
- Checks are exact about state but cannot judge tone or helpfulness of free text.
- The world is synthetic. It is built to be realistic enough to expose tool-use and policy
  failures, not to model a real business.

## ✦ License

MIT, see [LICENSE](LICENSE).
