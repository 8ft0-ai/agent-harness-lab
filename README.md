# Agent Harness Lab

Open research and engineering for portable, extensible AI-agent runtimes.

## Purpose

Qualify and compare open-source agent harnesses, investigate runtime improvements, and publish reproducible evidence. Start with DeepSeek Harness, then Pi, OpenCode and other candidates. Keep harness-specific dependencies isolated; extract shared interfaces only after at least two real integrations establish the need.

## Scope

- Headless, event-driven and interactive execution.
- Model-provider compatibility and resource accounting.
- Durable state, cross-runner continuation and failure recovery.
- Extensions, orchestration and controlled harness optimisation.
- Portable deployments on GitHub Actions, containers and cloud jobs.

This repository studies its own software and experiments. Public GitHub Actions are for related development, testing and publishing, not unrelated private compute. Private source, prompts, credentials, operational memory and project checkpoints belong elsewhere.

## First milestone

The initial CI verifies an intentionally synthetic checkpoint across two disposable runners. This is a storage/transport smoke test, **not** evidence of native DeepSeek Harness session resumption. Real harness and provider qualification are tracked in Issues.

See [roadmap](docs/roadmap.md), [state contract](docs/state.md), and [security boundary](SECURITY.md).

## Licence

Original project code is MIT licensed. Upstream harnesses and dependencies retain their own licences.
