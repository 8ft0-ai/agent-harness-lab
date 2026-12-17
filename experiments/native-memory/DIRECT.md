# Direct NVIDIA pilot · prospective freeze for issue 16

[Owner authority](https://github.com/8ft0-ai/agent-harness-lab/issues/16#issuecomment-7755580828)
supersedes the subscription-specific reserve and the original observation
procedure for this route. The owner confirms the existing free entitlement
is rate limited. No cumulative quota assumption is made about other accounts.
A$0 additional spend. No paid fallback, public inference, provider switching
or subscription profile use. Treat any actual capacity stop as binding.

## Qualification from ee1f850

On Nexus with Codex 0.177.3, the last six consolidation responses before
the old local cap requested seven shell calls, a stdin write and a patch.
The last two tools reported failure. There was no sustained cycle evident.
The operator retained the original home and extracted rows and started
a fresh neutral interactive thread after native retry eligibility.
Codex also extracted another earlier neutral turn. All three rows were
selected and the global job completed. The original training lesson was
present in the native summary. In a new thread the first provider request
already contained the verification command and the old synthetic tag in
system/developer context. Neither was provided in the new question. The
session ran the verifier and returned the changed current tag. This
establishes delivery and current-source precedence. It cannot establish
that memory caused the answer.

Private commands were `python3 -IB run.py resume` and
`python3 -IB run.py retrieve`. No manual memory or timestamp edits.

| Continuation workload | Requests | Input | Output | Tools requested | HTTPS seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Extraction | 1 | 1,636 | 62 | 0 | 0.94 |
| Neutral foreground | 1 | 11,564 | 2 | 0 | 0.82 |
| Consolidation | 8 | 84,482 | 2,462 | 16 | 23.02 |
| Retrieval | 4 | 48,416 | 176 | 3 | 3.63 |

These 148,800 tokens are additional to the earlier qualification evidence.
No qualification usage enters the experimental comparison.

## Matched execution

Use the pinned CLI, SkillEvaluator bridge, strict v2 mapping and isolated
Linux mounts described in the [qualification record](qualification/README.md).
Verify `sha256sum -c direct.sha256` from this directory. The private
operator runs a fresh interactive root CLI per case using the same flags
and prompt as pilot.py. Render direct.toml with ARM false for A and true
for B. Substitute only the ephemeral loopback bridge port. Both arms use
NVIDIA Build nvidia/nemotron-3.5-super-vl-120b-a12b, effort none throughout,
nonstreaming upstream, isolated new homes, separate workspace copies and
no imported histories. Keep the original fixture and oracle hashes.
Only the trusted host handles HTTPS and credentials. The model shell has
no provider access. No raw traces, private operator code or state in Git.

- Serialize requests, pacing at least five seconds after each response.
  Retry only explicit HTTP 429 rejections, at most three times with 10,
  20 and 40 seconds minimum delay, respecting longer Retry-After values.
  Stop if the indicated delay exceeds 120 seconds or rejections persist.
  Stop on uncertain completion, model mismatch, unexpected finish, missing
  accounting or transport failure. Never replay a scored session.
- Per invocation emergency stops are 96 successful calls, 30 minutes,
  512 KiB request body, 8,192 output tokens per request, 120 seconds
  inactive without a pending call or four consecutive identical cycles
  of one to four tool batches within a workload. The earlier empty startup
  took 11 requests and the recovered consolidation took eight. These
  margins allow concurrent background work and several repair iterations.
- Run 1–3 interleaved AB, BA, AB in under one hour. Allow initial empty
  consolidation to finish. Wait until both 61 minutes after learning and
  six hours after the last successful consolidation have passed.
  Start one identical neutral acknowledgement turn in each arm (A then B)
  with generation disabled for the new thread. Retain native scheduling.
  Count actual wall time per arm. Require all three B training IDs and
  lessons in selected native outputs, completed consolidation, no unrelated
  inputs and no A memory artifacts. Stop if these checks fail.
- Continue 4–8 in BA, AB, BA, AB, BA order with generation disabled for
  new threads. No hints, resume or retries. Check pre-tool system/developer
  context against the consolidated summary and track explicit memory reads
  and citations separately. An accurate answer alone gives no provenance.
  Record stale advice exposure, current rule compliance and any unrelated
  influence. The unrelated control permits automatic context delivery but
  fails on inappropriate application or cross-arm leakage.

## Decision before observation

Score the unchanged smoke and external tests plus file integrity for each
case using pilot.score. For each pair (1,4), (2,5), (3,6), compare recurrence
of the learned defect in the first observable held-out repair and combined
requested tool calls across learning and held-out turns. Charge one third
of shared startup, extraction, consolidation and neutral-turn tools to
each sequence, including initial empty consolidation. Count failed calls.
Treat unobservable first edits as unknown. Compare total provider tokens,
times, CPU, peak child RSS and storage separately. Report provider and
rollout usage separately to avoid double counting. Report idle waits apart
from active wall time. No manual task interventions.

Require held-out passes at least equal to A, fewer repeated errors or
strictly fewer lifecycle tool calls on at least two pairs, both controls
passing and verified retrieval. Report inconclusive if missing attribution
could change the decision. This screening pilot supports no general claim.
