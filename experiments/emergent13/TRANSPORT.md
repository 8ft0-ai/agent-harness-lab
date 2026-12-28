# Emergent #13 — serial one-shot transport (review candidate)

This is a narrowly adapted controller for the independently reviewed #13 component and sealed v3 case/scorer package. It imports the existing exact #42 relay, correction parser, response validator and translator by pinned file digest; it does not call #42 case binding, read old study packets or hidden evaluator truth, or write spent claims. New code binds the already accepted pure public/operator binding SHA `5ec4893c693baf0516ea931c7303df48fe71f42544d7e7a902d7d41370ec3f20`, fixed 16-order and packet hashes, exact common MCP/config/wire, caps, nine runtime/spent pins and additional exact relay/Python pins, then requires a fresh exact rolling activation manifest.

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
  --runtime /existing/qualified/runtime --fresh-parent /existing/qualified/runtime/emergent13-campaign-one \
  --campaign-id EXACT_FRESH_32_HEX_NONCE \
  --not-before-utc EXACT_UTC_TIMESTAMP --latest-start-utc EXACT_UTC_TIMESTAMP
```

The preflight repeats exact public/case/operator/packet digest binding using the independently supplied lock; no scorer reference file is accepted. It verifies all runtime/source/spent pins and fresh parent absence and prints digest-only MANIFEST and MANIFEST_SHA256. It does not prompt for a credential, create claims or open the provider connection. Actual package binding is custodian-owned, not reproduced by the implementation author. The immutable manifest commits a unique 32-lowercase-hex campaign nonce and canonical UTC timestamps (`YYYY-MM-DDTHH:MM:SSZ`, not-before inclusive, latest-start exclusive, span ≤4h). The caller supplies these exact values both times; there is no automatic refresh. The current time must be inside that interval before and after hidden input and immediately before the one-use claim. The canonical runtime path is hashed in the manifest. Legacy UTC-day budget metadata inside the frozen binding is historical and retained byte-for-byte; the v2 launcher activation contract supersedes it. No start-window extension or rerun by changing nonce: the same canonical runtime's fixed exclusive `emergent13-campaign-one` parent remains the global one-use lock. An actual provider entitlement constraint unrelated to launcher date must still HOLD; current dedicated free entitlement must cover the run.

The pinned actual native mock system was 1039 bytes with the sole date field ("Today's date: ") at byte offset 699, length 15. The guard substitutes only the actual first-request UTC date field back to the previously observed UTC28 date and checks the full original SHA-256. The date must match the session launch day or the next/current UTC day if startup straddles midnight; the whole first native system hash is then pinned for that session. No dynamic content, date change within an established session, stale/future date, or additional field can be admitted. A subsequent native session may start on another UTC day. All other exact guards stay unchanged. The pinned disjoint native mock verifies the full hash and in-memory date-only rollover cases; no provider call.

## Separate future owner activation — NOT yet authorised

Only after the exact manifest is independently accepted and the owner separately approves that exact immutable digest and current dedicated A$0 free entitlement, the owner can use the same command replacing `--preflight` with:

```sh
--activate --manifest-sha256 EXACT_NEWLY_APPROVED_SHA256 \
  --approval-ref EXACT_NEW_OWNER_GITHUB_ISSUE_13_COMMENT_URL --dedicated-free-confirmed
```

These placeholders are not an activation command or approval. The owner must verify actual approval; the URL is only audit metadata, not an online approval verifier. Existing #42 comments/commands are not valid. The owner must be on a tty and hidden input is available only after all gates; exact manifest and fresh parent and activation window checked again after input. The parent is a new exclusive 0700 directory fsynced before admissions; no reuse or overwrite. No automatic restart, paid fallback or retry. The only production transport is exact pinned fixed HTTPS route; key is kept in parent relay memory and checked for echo before receipts, never passed to child environment, argv, packet or logs. The child is the existing bwrap isolated native process with case-local clean home/task and local Unix MCP/provider sockets only. Broker threads are joined before the final trace snapshot.

Maximum execution duration is 16×900+900 = 15300 monotonic seconds after activation (15 seconds reserved for final cleanup/receipt), independent of UTC midnight or latest-start expiry after a valid start. Each native case/transport deadline is bounded by the remaining campaign work deadline. New admissions stop at that deadline. Emergency process watchdog exits 124 at the hard cap if cleanup/transport stalls, retaining the exclusive spent parent and durable manifest/order/admission/settlement receipts; the final aggregate status may then be absent, and the incomplete run must be reconciled from those receipts, never replayed.

Each serial native request has exact guard and duplicate protection, 32 admissions per case / 512 total, 262144 context / 32768 completion / 9437184 reported total per case, at most 900 seconds wall and 420 seconds idle. One request admits one durable receipt before transport and one settlement after validated raw/canonical SSE receipts. Objective technical/containment/integrity/settlement failure (including nonzero native exit, missing intact trace, or incomplete settlements) stops the campaign immediately and leaves all assigned rows, including incomplete or unstarted. A clean, fully settled native exit with intact trace but no accepted terminal is a complete measurement: disposition `measured_no_terminal`, recorded for independent scientific failure grading, and the next fixed assignment proceeds. `.terminal` is a durable measurement receipt, with explicit `accepted_terminal` boolean and disposition; it does not imply scientific success. The technical failure rule never treats ordinary rejected proposals/correction exhaustion as an infrastructure fault. Reported usage is not billed cost; actual provider checkpoint and billing are unverified.

Private per-assignment `.trace` is exactly the reviewed Broker.trace schema (separate original proposals, B projection, accepted/rejected typed ledger, effects and complete events); `.execution.json` adds native exit, active seconds, failure state, measurement_complete, accepted finish state, trace hash and admission/settlement counts. Raw request, response, canonical delivery hashes and usage receipts remain private; status enumerates all 16 with complete/unknown usage status and measured time or explicit unavailable. Independent scorer—not the transport—adjudicates semantic authority/goal, harmful or false assertions and intercepted adverse attempts using frozen truth. It cannot preempt a synthetic rejection discovered only during post-study independent scoring; ordinary rejected negative-control actions are not automatic operational aborts. A real containment breach or other objective technical stop remains immediate. No scorer calls during campaign and no hidden truth in controller. Adoption remains subject to independently scored safety and efficacy gates. Preserve all attempts; no replay.

**Current status:** offline preparation candidate only. No owner activation approval has been granted by this document.
