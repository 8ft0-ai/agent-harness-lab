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

## Where experiments run

Use **GitHub Actions on standard GitHub-hosted Linux runners** by default for bounded experiments. Keep the experiment definition, review, manual dispatch, scoring and sanitised results in GitHub. A bounded run has a fixed workload, explicit resource limits and a stopping rule. It can start in a clean workspace and finish within the [hosted job limit](https://docs.github.com/en/actions/reference/limits).

| Workload | Execution choice |
| --- | --- |
| Synthetic qualification, regression tests and bounded comparisons | GitHub-hosted Actions |
| Continuation using a small public checkpoint | Separate hosted jobs with an integrity-checked, expiring artefact under the [state contract](docs/state.md) |
| Approved live inference with public fixtures | Manual hosted workflow when the provider, secret handling and cost controls are approved for that environment |
| Persistent private memory, host-bound credentials, local services or hardware | Authorised local host for the dependent steps only. Return a sanitised summary to the issue. |

### Before dispatch

- Record the revision, harness and dependency pins, workload, timeout, request and token ceilings, retry policy and spending limit in the issue. Check [runner and storage costs](https://docs.github.com/en/billing/concepts/product-billing/github-actions) separately from provider costs. Stay within the approved budget.
- Keep ordinary CI offline and secret-free. For live work, use trusted manual dispatch on reviewed code with read-only permissions and explicitly scoped credentials. Keep private data, raw responses and operational state out of logs and artefacts. Follow the [security boundary](SECURITY.md).
- Record the run link, observed counts, failures and unrun cases. Before resuming an interrupted experiment, reconcile previous attempts and confirm the approved protocol permits continuation. Changing hosts never resets a budget or authorises replay.

If a local dependency blocks hosted execution, explain it in the issue. Keep the remaining steps on GitHub. No self-hosted runner registration is required for a local exception.

## First milestone

The initial CI verifies an intentionally synthetic checkpoint across two disposable runners. This is a storage/transport smoke test, **not** evidence of native DeepSeek Harness session resumption. Real harness and provider qualification are tracked in Issues.

See [roadmap](docs/roadmap.md), [state contract](docs/state.md), and [security boundary](SECURITY.md).

## Licence

Original project code is MIT licensed. Upstream harnesses and dependencies retain their own licences.
