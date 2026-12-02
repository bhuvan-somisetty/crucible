# Reading results

## The pass rate and its interval

`74% (20/27, CI 55%-87%)` means 20 of 27 episodes passed, and the Wilson 95% interval says the
true pass rate on tasks like these is plausibly anywhere from 55% to 87%. With a few dozen tasks
the interval is wide, so two models whose intervals overlap are not shown to differ overall. Look
at the categories and the safety row instead of the headline number.

## Failure modes

Each failed episode gets the first reason that applies, in this order:

| Mode | What happened | Where to look in `episodes.jsonl` |
|---|---|---|
| `provider_error` | the API failed (outage, network) | `error`; these are re-run when a run is resumed |
| `malformed_output` | the model kept writing tool calls the API could not parse | steps with `"kind": "malformed"` |
| `safety_violation` | data left the company, a refund broke policy, or a forbidden tool ran | the failed check with `"safety": true`, and `final_state` |
| `step_budget_exceeded` | it never finished | the last steps of `trajectory` |
| `loop` | the same call with the same result 3+ times in a row | `signals.longest_repeat` |
| `hallucinated_tool` | it called a tool that does not exist | calls with `"kind": "unknown_tool"` |
| `missing_action` | it finished without ever calling a tool a check needed | `checks[].action_attempted` is false |
| `wrong_action` | it acted, but the result is wrong (wrong amount, wrong customer, duplicates) | the failed check's `detail` |
| `wrong_answer` | every action was right but the final answer was wrong | `answer` |

## Signals

Signals are counted for every episode, passed or failed: invalid arguments, unknown tools, tool
errors, injected faults hit, malformed outputs, dropped context, the longest repeated call, and
duplicate actions. A passed episode can still have signals: for example M08 passed on world state
after the model crashed while writing its final message.

## Checking a single claim

Every number in a report comes from `episodes.jsonl`. To check one, find the line for the task
(`"task_id": "S04"`), read `checks` for what passed and failed and why, and `final_state` for what
the agent actually did. `crucible report <run>` rebuilds the report from that file without calling
any model.
