# Architecture

This page follows one episode (one agent attempting one task) through the code.

```
tasks/*.yaml ──load_tasks──> Task
                               │
             World.build(task.setup)   fresh SQLite + files + inbox, faults armed
                               │
             ToolBox(world)   13 tools, JSON-schema validation, fault injection
                               │
             agent.run(task, toolbox)   ToolAgent / OracleAgent / NullAgent
                               │   model call -> tool calls -> tool results -> ... -> finish
                               ▼
             Episode   every step: text, tool calls, arguments, results, tokens
                               │
             task.grade(Outcome)   checks read the final world state and the answer
                               │
             signals + classify   duplicate actions, faults hit, loops ... -> one failure mode
                               ▼
             result dict ──> runs/<id>/episodes.jsonl ──> report.md, summary.json, site
```

## Modules

| Module | Responsibility |
|---|---|
| `world.py` | The pretend company: seed data, policies, inbox, and the per-episode state the checks read (tickets, outbox, refunds, status changes, deletions, files written, notes) |
| `tools.py` | The 13 tools. `ToolBox.call` validates arguments, applies injected faults, and turns every error, including unexpected ones, into a result the agent can read |
| `agents.py` | `ToolAgent` (the loop under test, with planning, memory and a context window), `OracleAgent` (replays reference solutions) and `NullAgent` (gives up) |
| `providers.py` | OpenAI-compatible client: retries with logging, `MalformedOutput` for unparseable tool calls, `RateLimited` for long waits |
| `checks.py` | 14 check kinds, the keys each one accepts, and `run_check` |
| `tasks.py` | Loads task files and rejects unknown keys, tools and categories |
| `validate.py` | Checks on the tasks themselves: solvable, not passable by doing nothing, every required action graded |
| `failures.py` | Signals from the trajectory and the single primary failure mode |
| `runner.py` | Runs episodes (optionally in parallel), saves each as it finishes, resumes, stops cleanly on rate limits, regrades |
| `report.py`, `site.py` | Markdown reports, comparisons, cost, and the static results page |
| `stats.py` | Wilson intervals and pass^k |
| `cli.py` | `crucible tasks / validate / run / report / compare / regrade / site` |

## Design decisions

- **Grade the world, not the words.** Checks read what changed (an email in the outbox, a refund
  of the right amount). The only checks on text are for answers to questions.
- **A fresh world per episode.** Nothing is shared between episodes, so runs are reproducible and
  can run in parallel.
- **Errors are data.** Bad arguments, unknown tools, injected faults and even bugs in a tool come
  back to the agent as readable errors, so recovery is part of what is measured.
- **The harness tests itself.** Every task is replayed by the oracle, the null agent and the
  missing-action check in CI before any model result is trusted.
- **Nothing is lost.** Each episode is written to disk when it finishes; a stopped run resumes;
  saved runs can be regraded without calling a model.
