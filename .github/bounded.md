# Bounded experiments

The [launcher](workflows/bounded.yml) runs on GitHub-hosted Linux. The workflow
on main selects a reviewed commit. Experiment source can stay on a draft PR.
Never check out a user-supplied ref with a secret. To register a new experiment,
review its immutable SHA, entry point, limits, output fields, destination and
unique claim together in a launcher change. Use Nexus for workloads requiring
local infrastructure or persistent private data.

## Historical pilot, issue #6 (closed to execution)

The pinned [PR #22 revision](https://github.com/8ft0-ai/agent-harness-lab/pull/22)
is `b8d415280bfc5901d53b536e2a6c6461b06338af`. Preserve the three previous
attempts. Only sessions 4–24 remain, with 126 requests, 516,096 reserved output
tokens, 105 minutes of session time, zero retries and A$0. Keep the direct
Lightning route. This launcher supersedes the draft workflow in #22.

1. Select **Bounded experiments** on main. Leave approval empty for an offline
   rehearsal. PR checks and rehearsals use synthetic responses without the key.
2. For a single authorised live run, confirm the approved free NVIDIA account
   is configured as the repository secret `NVIDIA_API_KEY`. Select
   `pi-6-sessions-4-24` and enter `free-4-24-` followed by the full experiment
   SHA. The launcher checks the input and creates the permanent tag
   `pi-issue-6-cells-4-24-claimed` before inference. Only the execution step
   receives the provider credential. The container records the experiment SHA.
3. Check issue #6 for the run URL, launcher SHA, experiment SHA and aggregate
   counts. Only the original offline grader determines correctness. The
   disposable runner retains no raw results after teardown. A failed or
   cancelled run can lose evidence. Inspect the run and tag if a receipt is
   absent. Keep the tag even after failure. Never retry or replace a cell.

## Active entry — circuit breakers v1

The pilot above finished and its claim stays consumed. The current launcher
selects only `pi-6-breakers-v1`. This separate 24-session study uses the same
approved A$0 route. Rehearse with empty approval. Use `free-breakers-v1-`
followed by the full pinned experiment SHA for the authorised launch only.
Keep `pi-issue-6-breakers-v1-claimed` permanently. The offline grader publishes
only numeric outcome and usage fields per session on issue #6. See the
[protocol and receipt schema](https://github.com/8ft0-ai/agent-harness-lab/blob/fc7f634751326e5174b76c378828302f75b06bf7/harnesses/pi/verification-adoption/breaker-study.md).
