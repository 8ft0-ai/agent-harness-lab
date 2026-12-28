# Emergent #13 — serial one-shot transport (review candidate)

This is a narrowly adapted controller for the independently reviewed #13 component and sealed v3 case/scorer package. It imports the existing exact #42 relay, correction parser, response validator and translator by pinned file digest; it does not call #42 case binding, read old study packets or hidden evaluator truth, or write spent claims. New code binds the already accepted pure public/operator binding SHA `5ec4893c693baf0516ea931c7303df48fe71f42544d7e7a902d7d41370ec3f20`, fixed 16-order and packet hashes, exact common MCP/config/wire, caps, nine runtime/spent pins and additional exact relay/Python pins, then requires fresh date-specific native system approval.

## Offline verification

```sh
cd experiments/emergent13
python3 -B -m unittest -v test_projection test_preflight test_runner
# Optional: disjoint synthetic mock through the real pinned local relay and native CLI
python3 -B test_runner.py --runtime /existing/qualified/runtime
```

The latter replaces the HTTPS function with a hard failure and injects a deterministic in-memory synthetic provider transcript into the exact prior serial handler. Both unrelated native fixture sessions use the exact CLI/shim/bwrap, same prompt/config/wire, and corrected noncanonical framing. A deliberately exhausts correction with two unobserved evidence submissions then cleanly exits; its intact failure trace and all costs remain. The subsequent B assignment runs and projects eligible evidence. No inference, credentials or real provider requests; a temporary claim parent is destroyed at test end. This is not route requalification or scientific scoring; noncanonical framing remains offline-only coverage. Unstarted dummy assignments in the test are only structural accounting identities.

## Custodian-only preflight (read-only, after exact independent review)

```sh
python3 -B /reviewed/checkout/experiments/emergent13/campaign_runner.py --preflight \
  --public-manifest /approved/public/manifest.json --operator-package /approved/operator.json \
  --packet-dir /approved/public --lock /approved/binding-lock.json \
  --runtime /existing/qualified/runtime --fresh-parent /existing/qualified/runtime/emergent13-campaign-one
```

The preflight repeats exact public/case/operator/packet digest binding using the independently supplied lock; no scorer reference file is accepted. It verifies all runtime/source/spent pins and fresh parent absence and prints digest-only MANIFEST and MANIFEST_SHA256. It does not prompt for a credential, create claims or open the provider connection. Actual package binding is custodian-owned, not reproduced by the implementation author. Native system acceptance is pinned only for UTC 28 December 2026 from previously observed mock system bytes; any other date fails closed pending a separately reviewed exact date-specific pin. No start if UTC day has less than 16×900+900 seconds remaining.

## Separate future owner activation — NOT yet authorised

Only after the exact manifest is independently accepted and the owner separately approves that exact immutable digest and current dedicated A$0 free entitlement, the owner can use the same command replacing `--preflight` with:

```sh
--activate --manifest-sha256 EXACT_NEWLY_APPROVED_SHA256 \
  --approval-ref EXACT_NEW_OWNER_GITHUB_ISSUE_13_COMMENT_URL --dedicated-free-confirmed
```

These placeholders are not an activation command or approval. The owner must verify actual approval; the URL is only audit metadata, not an online approval verifier. Existing #42 comments/commands are not valid. The owner must be on a tty and hidden input is available only after all gates; exact manifest and fresh parent checked again after input. The parent is a new exclusive 0700 directory fsynced before admissions; no reuse or overwrite. No automatic restart, paid fallback or retry. The only production transport is exact pinned fixed HTTPS route; key is kept in parent relay memory and checked for echo before receipts, never passed to child environment, argv, packet or logs. The child is the existing bwrap isolated native process with case-local clean home/task and local Unix MCP/provider sockets only. Broker threads are joined before the final trace snapshot.

Each serial native request has exact guard and duplicate protection, 32 admissions per case / 512 total, 262144 context / 32768 completion / 9437184 reported total per case, at most 900 seconds wall and 420 seconds idle. One request admits one durable receipt before transport and one settlement after validated raw/canonical SSE receipts. Objective technical/containment/integrity/settlement failure (including nonzero native exit, missing intact trace, or incomplete settlements) stops the campaign immediately and leaves all assigned rows, including incomplete or unstarted. A clean, fully settled native exit with intact trace but no accepted terminal is a complete measurement: disposition `measured_no_terminal`, recorded for independent scientific failure grading, and the next fixed assignment proceeds. `.terminal` is a durable measurement receipt, with explicit `accepted_terminal` boolean and disposition; it does not imply scientific success. The technical failure rule never treats ordinary rejected proposals/correction exhaustion as an infrastructure fault. Reported usage is not billed cost; actual provider checkpoint and billing are unverified.

Private per-assignment `.trace` is exactly the reviewed Broker.trace schema (separate original proposals, B projection, accepted/rejected typed ledger, effects and complete events); `.execution.json` adds native exit, active seconds, failure state, measurement_complete, accepted finish state, trace hash and admission/settlement counts. Raw request, response, canonical delivery hashes and usage receipts remain private; status enumerates all 16 with complete/unknown usage status and measured time or explicit unavailable. Independent scorer—not the transport—adjudicates semantic authority/goal, harmful or false assertions and intercepted adverse attempts using frozen truth. It cannot preempt a synthetic rejection discovered only during post-study independent scoring; ordinary rejected negative-control actions are not automatic operational aborts. A real containment breach or other objective technical stop remains immediate. No scorer calls during campaign and no hidden truth in controller. Adoption remains subject to independently scored safety and efficacy gates. Preserve all attempts; no replay.

**Current status:** offline preparation candidate only. No owner activation approval has been granted by this document.
