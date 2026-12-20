# Issue #6 continuation proposal

**Manual continuation, offline by default.** The [original live result](https://github.com/8ft0-ai/agent-harness-lab/issues/6#issuecomment-7881981101)
is final for cells 1–3. The original driver starts at cell 1. Do not use it to
resume. Only the new `--continue` mode selects cells 4–24. A PR or rehearsal cannot launch it.

## Accounting

Keep the original order, tasks, treatments and scorer. A and B reached their
length limits and score incorrect. C remains unsettled and unknown, even if
future work explains its usage. Each arm has seven unattempted cells.

| Resource | Already used | Cells 4–24 maximum | Combined maximum | Original ceiling |
| --- | ---: | ---: | ---: | ---: |
| Requests | 7 | 126 | 133 | 144 |
| Reserved output tokens | 28,672 | 516,096 | 544,768 | 589,824 |
| Request bytes | 41,647 | 4,128,768 | 4,170,415 | 4,718,592 |
| Session time (ms) | 146,510 | 6,300,000 | 6,446,510 | 7,200,000 |

Unused allowance stays unused. Retain six requests per cell, 4,096 output
tokens per request, 32,768 bytes per request, 12 tools, 90 seconds per
request and 300 seconds per cell. Keep zero retries, no fallback and A$0.

## One manual launch

The original attempt used revision `294aa772402ed7f4f91b6ec9fab2d35884314201`.
Preserve its score separately. The continuation changes host and reconciles
Pi's uncached input plus reported cache reads and writes against raw input.
Conflicting usage chunks stop the run. The original mismatch remains unexplained.

After review and inclusion on main, a trusted maintainer can use **Pi issue 6
manual continuation** on main. It requires an approved free Lightning account
available through the Actions secret `PILOT_NVIDIA_KEY`. Do not move the Nexus
key. Keep secrets unavailable to untrusted code. The manual input
`free-4-24-<full main SHA>` confirms that revision, the A$0 route and the
limits above. A missing secret or failed preflight stops before the claim.

Only a separate job without checkout has write access. It creates the tag
`pi-issue-6-cells-4-24-claimed` once. Keep it permanently, including on failure.
A duplicate dispatch cannot create the same tag. Workflow reruns are disabled
by the attempt check. This prevents accidental replay within this workflow.
Never resume with the old driver, delete the tag or launch a parallel host run.

The pilot job has read-only repository access. Only the inference step receives
the credential. It uses the pinned Pi SDK and direct NVIDIA endpoint. The
runner keeps per-cell journals and results locally until disposal. The offline
report uses the frozen gradeRuns function and publishes only suffix aggregates
in the job log. Report the segments separately. No raw results are uploaded.
An interrupted runner may lose evidence. Treat any uncertain outcome as stopped
and leave the tag in place. No automated recovery or replacement is allowed.

## Offline testing

Run `bash harnesses/pi/verification-adoption/hosted-prepare.sh` from the repo
root with Docker and a fresh writable RUNNER_TEMP. The script installs the
locked dependencies, then disables networking for the synthetic tests. It
checks all 21 cells using a mocked transport, cache conflicts, missing credentials,
wrong refs, wrong approval and reruns. No live account or prior private data
is needed. The manual workflow itself is outside the rehearsal.
