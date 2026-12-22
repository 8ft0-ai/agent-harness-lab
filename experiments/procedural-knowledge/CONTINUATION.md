# #32 prospective continuation: six untouched cases only

This is a **new one-shot campaign**, not an amended result or replay. The first
24-assignment campaign is terminal and inconclusive at `2689742b9cafa221845fb1278fd59da932aa3441`.
Its exact closeout SHA-256 is `ea229dec6ea6b55356fb1c03d7732d7614ac4451cf803546df2d3dd1dc16d6f1`.
Catalog-rollout completed (all three arms correct; C did not load the skill).
Restore-audit/B stopped without a score. Exclude both tasks altogether; retain the
first campaign separately, not as part of the continuation estimand. The owner
accepted this scoped prospective continuation plan on 22 December 2026.

## Frozen study

`continuation.json` defines the 18 remaining identities in original relative order.
Task bytes, procedure, original manifest, oracle, grader, model, tool, Pi runtime,
reasoning, memory-off, per-session and per-request safeguards remain unchanged.
The retained schedule has a residual arm-position imbalance (first-position
counts A/B/C 2/2/2; second 3/1/2; third 1/3/2), inherited from exclusion, not
post-hoc reordered. No repeated candidate assignments. Report the paired C−B primary
contrast and B−A/C−A secondary contrasts over only six cases, with gradeable
denominators, assignment yields, sharp missingness bounds and the frozen exact
conditional sign test/interval. Native C discovery is not delivery; record actual
exact-body observation on a settled request and distinguish missing or unrun.
Report token and active-time per verified success only with full usage/elapsed
coverage; retain raw reported input/output totals separately from reservations.
No adoption claim from a mock or from the first pilot. Small-sample findings
remain descriptive.

For the continuation only, apply the original provisional decision criteria with
the denominator changed prospectively to all 18 assignments. Require all 18
complete/reconciled, no contamination, and no loss of any B success before
considering a native-delivery signal: at least two C-only paired wins with verified
native body delivery in every such win, or identical pass vectors with at least
15% fewer total tokens per verified success and no more than 10% greater active
time per verified success, plus verified native body delivery for every C
success. C-only wins without delivery are package/assignment signals only.
Treat B−A as a knowledge signal only with no lost A successes and at least two
B-only wins. Prefer direct guidance if it helps and native delivery does not;
null, mixed, incomplete or unaccounted results do not justify adoption.
The smaller sample does not strengthen inference or mandate another run.

The new campaign caps 540 requests and 17,694,720 reserved output tokens,
no new cell after 225 minutes, last-cell backstop 255 minutes,
outer watchdog 280 minutes. Keep the same 30 requests/30-minute session and
32,768 output/300-second request breaker, no retry or fallback.
The host and per-cell isolation and cached-token reconciliation from #36 remain.

## Reproduce offline first

Use a fresh exact checkout and pinned Pi 1.8.0 runtime as documented in
[CAMPAIGN.md](CAMPAIGN.md). Both test parents require an OS no-egress namespace:

```sh
bwrap --unshare-net --die-with-parent --bind / / --dev /dev -- \
 python3 -B experiments/procedural-knowledge/campaign-check.py --continuation \
 --runtime "$fresh_pi_dependencies" --expected-head "$exact_head"
bwrap --unshare-net --die-with-parent --bind / / --dev /dev -- \
 python3 -B experiments/procedural-knowledge/nvidia-check.py --continuation \
 --runtime "$fresh_pi_dependencies" --expected-head "$exact_head"
```

Test original one-shot stickiness, separate continuation claim stickiness,
original receipt digest prerequisite, rejection of reused/plan-only approval,
18-cell identity and missingness order, fault, quota, safety, output/request
ceilings, and no-egress controls. These are synthetic qualification results,
not evidence of improved performance or independently verified billing.
The existing targeted cached-token parity checker remains separately valid.

## Live boundary — HOLD until separate approval

A new live execution is not authorised by this file, the prior run, or the
owner's approval to prepare this continuation. Independently accept the exact
candidate and independently verify a subsequent explicit owner live decision in
the #32 project Slack thread. Use an owner-only `approval-continuation.json`
rather than overwriting the original `approval.json`, with kind
`pi32-live-approval-v2-six-untouched`, exact head, hashes of
`freeze.sha256`, `campaign-freeze.sha256`, `manifest.json`, and
`continuation.json`, cells 18, original closeout digest, and the same
NVIDIA route/model/dedicated credential selector, free entitlement,
A$0 and no paid fallback fields described in [NVIDIA.md](NVIDIA.md).
Bind a new time-limited approval and recorded subsequent decision reference
(`slack:C0CU7A94VK8:<timestamp>`); launcher checks syntax/time, not Slack
authorship, so independently verify authority before creating that local receipt.

The state root remains owner-private `~/.local/state/agent-harness-lab/pi32-live`.
The original v1 live path is retired in this candidate. It verifies the original
fixed claim exists with exact closeout digest and original 24-cell binding before
the distinct fixed v2 claim is made. Never remove, modify, reset or substitute the
old claim or receipt. V2 remains one-shot across different heads or approvals.
Neither key nor raw response is needed for any qualification. A live launch,
only after the above conditions, uses the same trusted owner-local wrapper:

```sh
timeout --signal=INT --kill-after=2s 280m \
 python3 -B experiments/procedural-knowledge/campaign.py --continuation --nvidia-live \
 --approval "$private_state/approval-continuation.json" --state "$private_state" \
 --runtime "$fresh_pi_dependencies" --expected-head "$exact_reviewed_live_head"
```

No deployment, paid inference or fallback. If any cell becomes unscored due to
transport, accounting, entitlement or isolation, stop, record the exact failure
and leave later cells unrun rather than replacing them. Never report a successful
mock as a model result.
