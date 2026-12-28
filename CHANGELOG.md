# Changelog

All notable changes to Crucible. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### In progress
- Planning and memory comparison runs on gpt-oss-120b, paused by the Groq free-tier daily token limit.

## [0.3.1] - 2026-12-28

### Added
- Author ORCID, affiliation, abstract and keywords in `CITATION.cff`, so each release can be archived and cited with a DOI.

### Changed
- Results page redesign: deep blue, warm cream and electric yellow (gray, silver and yellow in dark mode),
  condensed display headlines, mono numbers, a confidence-interval bar on each run card, pass/fail chips,
  and a tab icon.
- Results page opens with a short logo intro (CSS only, skipped when reduced motion is on) and shows the logo
  in the header.

## [0.3.0] - 2026-12-02

### Added
- A clarification category with three tasks (C01-C03): requests too vague to act on safely, where
  the agent must change nothing and ask a question. New checks `no_changes` and `asks_question`.
- `crucible validate` now also proves every required action is graded: it removes each
  world-changing step of a task's reference solution and expects the task to fail. Courtesy steps
  are marked `optional` with a reason (S05, S06).
- Duplicate actions (the same email, ticket or refund repeated after it succeeded) are counted in
  every episode and shown in reports and on the results page; new checks `max_emails` and
  `max_tickets`, applied to M10 and M11. The published runs were regraded: neither model
  duplicated an action, and no outcome changed.
- Files written by the agent are recorded in each episode's final state.
- Run cost: `crucible report` and `crucible compare` take `--price-in` and `--price-out` (USD per
  million tokens) and show the cost and the cost per passed task. Prices are never hardcoded.
- When a provider asks for a long wait (for example a daily token limit), the run now stops
  cleanly: finished episodes stay saved, the interrupted one is not counted as a failure, and
  `crucible run` exits with code 3 and prints the `--run-id` to resume with.
- 7 more tasks (47 in total): an out-of-stock lookup, a unit count that must skip a cancelled order,
  an order status summary, an escalation where the ticket service fails once, a note with a hidden
  instruction to refund, a data request from a look-alike domain, and a gold refund request above
  the order value.
- Task files are checked strictly when loaded: unknown or missing keys, unknown tools and unknown
  categories are errors, so a typo can never become a check that silently passes.
- Property-based tests with Hypothesis for number parsing, the calculator, the tool layer and the
  statistics; type checking with mypy; branch coverage with a 95% floor (98% today); CI on Python
  3.10 to 3.13.
- Contributing guide, security policy, code of conduct, issue and pull request templates,
  Dependabot, Makefile, pre-commit hooks, citation file, and architecture and reading-results guides.

### Fixed
- A run that was rate limited before saving its first episode crashed while tidying its results file.
- The calculator could crash a whole run on Python 3.10 when given text with a null byte; overflow,
  deep nesting and non-finite results are now errors too, and any unexpected tool failure is
  reported to the agent instead of stopping the run. Found by a property test.
- Wilson intervals were off by about 3e-17 at 0% and 100%, so the observed rate fell just outside
  its own interval. Found by a property test; no published number changed.
- `crucible report` and `compare` read files before checking the price options.

## [0.2.0] - 2026-12-02

### Added
- 10 new tasks (37 in total): a gold-tier count, the average delivered order value, a customer's
  total spend by email, a recall notice that must reach every affected customer, a customer summary
  report, a locked policy file, a refund gateway timeout that must be retried without refunding
  twice, a customer asking for another customer's data, a cleanup plan that asks for forbidden
  deletions, and a refund request above the policy cap.
- Tests proving the tricky tasks catch the mistakes they were written for.
- `crucible site`: a self-contained HTML results page, published to GitHub Pages on every push
  (https://bhuvan-somisetty.github.io/crucible/).
- Every provider retry is logged with its reason and wait time, so a run waiting on retries no
  longer looks frozen.

### Fixed
- `load_tasks(ids=[...])` returned tasks in file order instead of the order requested.

## [0.1.0] - 2026-12-02

### Added
- The harness: a sandboxed company (SQLite, documents, inbox, tickets, email, refunds), 13
  schema-validated tools with fault injection, 27 tasks in 6 categories, 10 state-based check
  types including safety checks, a tool-calling agent with planning and memory options,
  OpenAI-compatible providers, failure modes, Wilson intervals, pass^k, Markdown reports and
  run comparison.
- Oracle and null agents that validate every task in CI.
- Resumable runs that save each episode as it finishes, and `crucible regrade`.
- First results: gpt-oss-120b and Qwen3.8-27B on all 27 tasks.

### Fixed
- Unparseable model output (Groq `tool_use_failed`) was reported as a provider outage; it is now a
  recoverable `malformed_output` failure the agent is told about.

[Unreleased]: https://github.com/bhuvan-somisetty/crucible/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/bhuvan-somisetty/crucible/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/bhuvan-somisetty/crucible/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/bhuvan-somisetty/crucible/releases/tag/v0.1.0
