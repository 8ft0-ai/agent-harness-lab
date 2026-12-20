# Issue #6 continuation proposal

**Offline rehearsal only.** The [original live result](https://github.com/8ft0-ai/agent-harness-lab/issues/6#issuecomment-7881981101)
is final for cells 1–3. The original driver starts at cell 1. Do not use it to
resume. This proposal neither changes the driver nor authorises another run.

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

## Hosted design to review before live use

1. Approve a new revision and manifest binding the prior score digest, source
   hashes, suffix and limits. Independently review the settlement change.
   Require a trusted manual dispatch on that revision, a protected environment
   and separate approval of hosted credentials. Never move the host key.
2. Before dispatch, reconcile the prior result against its private digest.
   Use one durable, atomic run claim per cohort outside the disposable runner.
   Reject reruns, a conflicting claim, missing evidence or uncertain state.
   GitHub concurrency alone cannot prevent a later replay. The planner validates
   supplied history within one invocation only. It does not implement a claim.
3. Allow only the ordered suffix on a standard hosted Linux runner. Bind usage
   to the physical attempt, model and response identity. Compare reported raw
   input to the sum of uncached input, cache reads and cache writes. Require
   the cache breakdown to agree and retain all other original guards. Preserve
   the breakdown when checking repeated usage chunks. The cached-token case
   is a hypothesis, not an explanation of the previous stop.
4. Stop on interruption, uncertain settlement or lost accounting. Keep the
   claim consumed. Use a fresh private output directory, never a public
   workflow artefact for raw results. Score with the original grader offline.
   Reconcile the three original rows and 21 suffix rows by frozen identity
   in private storage. Report both segments separately, including missing
   observations, before any combined analysis. Disclose the host and accounting
   change. Publish only allowlisted aggregates and integrity evidence.

The live claim, credential setup, private evidence path and dispatch integration
remain outside this rehearsal. If any is unavailable, keep live execution off.

## Reproduce the rehearsal

From this directory run `node continuation.test.mjs`. The PR workflow uses a
pinned Node image without networking. No harness sessions, secrets, package
installation or private results are needed. The tests check the source pins,
order, budgets, synthetic stop conditions and candidate cache comparisons.
