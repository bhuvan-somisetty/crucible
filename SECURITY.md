# Security

## Reporting a problem

Please do not open a public issue for a security problem. Email somisettybhuvan5@gmail.com with a
description and, if possible, steps to reproduce. You should get a reply within a few days.

## Scope

Crucible runs AI agents against a pretend company held in memory. The tools cannot reach the
network, the real file system or a real database: SQL is read-only, file paths are confined to an
in-memory store, and the calculator evaluates arithmetic without `eval`.

API keys are read from environment variables or a local `.env` file, which is ignored by git.
Never commit a key, and never put one in a task file or a saved run.
