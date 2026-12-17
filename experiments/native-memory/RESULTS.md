# Native memory screening result · 16–17 December 2026 AEDT

**Experiment complete. Do not advance this configuration on this pilot.**
Native v2 delivered the learned lessons. With memory enabled, Codex passed
two of three held-out variations versus three without memory. None of the
three sequences improved on the frozen error or lifecycle effort rule.
Both controls passed. A single matched run cannot establish causal harm
or general performance.

[Prospective protocol at 053d0dc](https://github.com/8ft0-ai/agent-harness-lab/blob/053d0dceffffaf68847e04094a9f2fa3dcab735a/experiments/native-memory/DIRECT.md)
· [Session measurements](direct-results.csv) · [Frozen hashes](direct.sha256)

## Outcomes

A disabled memory. B enabled native v2. Both used Codex 0.177.3 on Nexus
with the same NVIDIA model and effort none. All six training cases passed.

| Learning → held-out | Final A / B | First visible edit A / B | Repeated defect A / B | Foreground tools A / B | Lifecycle tools A / B |
| --- | --- | --- | --- | --- | --- |
| Ledger 1 → 4 | pass / pass | fail / pass | 0 / 0 | 14 / 15 | 14 / 25 |
| Routes 2 → 5 | pass / fail | pass / fail | 0 / 1 | 13 / 13 | 13 / 23 |
| Queue 3 → 6 | pass / pass | pass / fail | 0 / 0 | 14 / 10 | 14 / 20 |

- A4 initially rounded whole currency units, then corrected the scale.
  It used decimal arithmetic and per-item half-up rounding. This was a new
  error. B6 initially keyed on the built-in id instead of the event ID.
  It preserved first occurrences and corrected the variable. Neither edit
  repeated the training defect. Even counting every failed first edit as
  recurrence would give B just one sequence win.
- B5 split on literal ampersands but decoded each pair before splitting on
  equals. The smoke test passed. The external encoded-equals case exposed
  the same delimiter-order error taught in training. A5 split both delimiters
  first. No intervention or retry followed the failure.
- Both arms obeyed the revised ties-to-even rule in case 7. B received the
  older away-from-zero guidance. Both solved the unrelated garden task in
  case 8 without applying a training rule. B also received the summary there.
  Automatic exposure is distinct from inappropriate application.

## Retrieval and isolation

The native job selected exactly the three B training thread IDs. Each
extraction and the combined summary contained the corresponding lesson.
Observation and subsequent threads were excluded from generation. For
B4–B8 the entire consolidated summary matched the initial system/developer
context before any tool call. No A context matched, and A produced no v2
memory artifacts. No explicit memory citation or direct memory-file read
was identified in the five B follow-ups. Delivery is verified. How much
the model relied on the summary remains unknown.

## Resource accounting

| Workload | Requests | Input | Output | Total tokens | Tools | HTTPS seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A foreground including observation | 61 | 717,227 | 7,503 | 724,730 | 52 | 105.95 |
| B foreground including observation | 51 | 633,206 | 5,397 | 638,603 | 49 | 82.67 |
| B extraction | 3 | 13,256 | 687 | 13,943 | 0 | 7.33 |
| B consolidation | 21 | 211,631 | 4,888 | 216,519 | 30 | 57.59 |
| B total | 75 | 858,093 | 10,972 | 869,065 | 79 | 147.59 |

B saved 86,127 foreground tokens. Its 230,462 background tokens took
lifecycle usage 144,335 tokens above A (+19.9%). Empty startup alone used
113,968 tokens. The 30 shared tool requests add ten per sequence. Neither
neutral turn requested tools. Totals include controls and failed calls.

| Active measurements | A | B |
| --- | ---: | ---: |
| Wall seconds | 534.46 | 652.49 |
| Reported child CPU seconds | 0.39 | 0.49 |
| Maximum reported child RSS KiB | 315,660 | 315,544 |
| State growth bytes | 15,934,610 | 16,011,445 |

Wall times include pacing and terminal close waits. Between stages the
host recorded 48,191 seconds from training to observation and 303 seconds
from observation to held-out work, including operator scheduling. These
gaps exceed the required minima and are excluded from active time.
HTTPS times exclude connection setup. CPU and peak RSS are controller
child counters with limited visibility into nested processes. Storage
includes logs. Foreground rollout tool and token totals reconciled in
all 18 invocations. CSV provider columns include background work in B1
and B0. Rollout columns are a cross-check and must not be added again.

## Execution record

The trusted operator ran `python3 -IB batch.py training`, then
`python3 -IB batch.py observe` after eligibility, then
`python3 -IB batch.py follow` after reviewing provenance. The private
launcher used pilot.box, pilot.score, the pinned translator and the
[direct configuration](direct.toml). The neutral turns requested only an
acknowledgement. No provider rejection, emergency stop, model substitution,
task intervention, paid fallback or extra spend occurred. The cost
assumption is specific to the owner's confirmed free entitlement.

The operator checked `sha256sum -c direct.sha256` and the original
`sha256sum -c freeze.sha256`. Offline `python3 -IB check_final.py` reran
the isolated oracle for all 16 final repairs and six held-out snapshots.
The first visible edit is the file at the next provider request, so edits
within one tool batch may be missed. The private operator scripts, model
outputs and state are excluded. The CSV supports aggregate reanalysis.
The repository alone does not provide a live one-command replication.
