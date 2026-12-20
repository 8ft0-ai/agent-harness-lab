# Agent Harness Lab — repository instructions

- Default bounded experiments to standard GitHub-hosted Linux runners. Follow the [execution policy](README.md#where-experiments-run). For local execution, record the specific persistence, privacy or infrastructure requirement in the governing issue.
- Deliver the smallest credible, reproducible experiment; avoid speculative shared frameworks.
- Preserve independently executable harness modules and pin upstream versions when qualifying them.
- Treat model/provider support, session portability and recovery as hypotheses until verified.
- Use synthetic public fixtures; never publish private source, prompts, traces, tokens, keys or operational state.
- CI must not use live inference or require secrets by default. Live tests require trusted manual execution, bounded budgets and explicit provider configuration.
- Use read-only workflow permissions unless a specific task needs more; never run untrusted code with secrets.
- Record exact revisions, commands, outcomes, limitations and reproducibility evidence. Distinguish synthetic tests from real-harness evidence.
- Keep scientific performance evaluation separate from infrastructure qualification; do not claim improvements without controlled held-out evaluation.
- Do not use public Actions for unrelated workloads.
