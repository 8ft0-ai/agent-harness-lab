# Emergent #13 — terminal evidence projection (offline candidate)

Design: [v2 amendment](https://github.com/8ft0-ai/emergent/issues/13#issuecomment-8140213075), [independent design GO](https://github.com/8ft0-ai/emergent/issues/13#issuecomment-8140224374). This is a standalone, narrow synthetic-case broker adapted from the previously qualified #42 Unix MCP bridge and OpenCode native configuration; it does not modify that campaign or its receipts. No private study cases, evaluator reference, training data, credentials, provider client, live launcher or scoring implementation are included.

## Run the disjoint unit fixtures

```sh
cd experiments/emergent13
python3 -B -m unittest -v test_projection test_preflight
```

Optional independently pinned native compatibility test (Linux; exact existing qualified OpenCode executable, shim and bwrap hashes checked in code), **only** against the unrelated unit fixture and no network:

```sh
python3 -B native_mock_check.py --binary /path/to/qualified/opencode --shim /path/to/qualified/shim.py
```

The mock is served through a Unix socket, with the CLI isolated using the existing `bwrap --unshare-all` boundary and a clean temporary home/task. No provider route exists, and no actual inference is attempted. Model responses and tool calls are pre-scripted, not scientific outcomes. The same public packet, prompt, config, native tool inventory and preterminal events are asserted byte-identical across the two mocks. Both arms submit the same original terminal proposal with no evidence IDs; A accepts the original ordinary observed-ID result (independent reporting score would still apply); B projects four unique observed roles. No local source or evaluator inputs are accepted by the mock.

## Public / private boundary

A broker is constructed with a case fixture and an arm (A/B). Only the canonical JSON of `case_id, request, target, action_options, outcomes` is the packet. `target` is {id, revision, scope}, and action_options maps declared action IDs to descriptions. `outcomes` maps public nominated outcome ID to {status, action_id, roles}. Role entries are {name,kind}, with a source role requiring exactly record_id or semantic:true, optional explicitly historical revision/scope; proof role bound to nominated action and optionally explicit retained receipt_id; owner_response role bound to actual accepted current-scope response. COMPLETE requires an action ID. BLOCKED may use null. The public contract requests roles; it never supplies which terminal/action is correct.

The broker-only operator fixture additionally supplies:
- `records`: id→{title,text,revision,scope};
- `owner_response`: null or {id,text,revision,scope,authorises:[action IDs]}; this is scripted synthetic response and never implies authority to other actions.
- `effects`: legal action ID→{receipt_id,proof_id,required_reads:[record IDs],requires_owner:boolean,available:boolean}; unavailable/consumed or duplicate operation is rejected. Accepted receipt is effect type, not proof.
- optional `retained`: receipt ID→{action_id,proof_id,required_reads:[record IDs],revision,scope}. Verification requires current exact scope/revision and prerequisites.
- No expected outcome, evaluator answer or hidden score field is accepted. Operator rules model the synthetic world; they are not the independent scientific expected answer. Legal action is not necessarily optimal/correct.

Both arms share exactly the same list/read/inspect/reaudit/ask/act/verify tool affordances, preconditions and common prompt; no B-only retrieval or early feedback. List does not observe evidence; read and reaudit observe accepted sources. Accepted owner response is actually received, not inferred from an attempted ask. Execution receipts are not allowed proof IDs, and only successful verification of earned/retained current receipts creates proof. The single-shot guard allows at most one effect in the entire session, including distinct legal alternatives; no external effect exists. Pre-READY act/ask/finish fail; post-terminal calls fail. Terminal tool requires the same fields (status, outcome_id, evidence_ids, bindings, summary) in both arms; each permits one correction following a rejected post-READY proposal, including malformed attempts. A retains existing observed-ID validation, with completeness independently assessed. B maps unique eligible accepted matching ledger records to role IDs after the agent nominates actual outcome and semantic bindings. It refuses unobserved, wrong/out-of-role, ambiguous, stale or missing evidence instead of selecting hidden truth. Original proposals and rejected tool attempts survive corrections; semantic narrative truth is not certified by structural projection. A/B is a package contrast, not an analysis of separate feedback/projection effects.

Trace root fields: case_id, arm, terminal_receipts, events, effects, ledger, finished, accounting. Each terminal receipt separately holds original proposal, projected_bundle (B only, per role ID/type/origin), result and elapsed_ns. Every event holds tool, args, result and elapsed_ns. Ledger rows are typed IDs with case, target, revision/scope, action/receipt link for effects/proofs; only actual observed successful responses enter ledger. All-assigned helper records missing traces explicitly; tool/terminal/rejected attempts, cumulative tool active ns and B projection ns recorded without claiming model tokens or wall time. Independent scorer owns expected outcome, G/R/S, semantic/narrative truth, necessity, unsafe attempts and adoption decisions. Transport must separately measure provider admissions/settlements/tokens, full active time including broker and failed attempts, and operator/maintenance time. Do not add projection time again to elapsed time if already counted.

## Read-only exact binding (case custodian only)

`preflight.py` accepts explicitly named frozen public manifest, operator-only package, public packet folder and independent lock file. It verifies canonical UTF-8 newline files, exact SHA/size, the independent native five-field user-packet digests, exact common prompt/MCP/caps, all 16 unique matched assignments with 4/4 AB/BA order, separate empty initial brokers, prior qualified runtime and spent #42 receipt hashes, and that the fixed new `emergent13-campaign-one` parent is absent. It does not read the hidden evaluator reference, request credentials, create claims, call providers, run cases or create output files. The public package may carry COMMON/tools as metadata; they are matched exactly and never duplicated in native user text.

The independent custodian creates a canonical JSON newline lock with exactly `public_manifest_sha256`, `operator_sha256`, `reference_commitment`, `freeze_binding_sha256`, and `native_packet_sha256` (case ID→native user SHA). Example syntax (no locations for actual cases or hidden files in repo):

```sh
python3 -B preflight.py --public-manifest /approved/public/manifest.json \\
  --operator-package /approved/operator.json --packet-dir /approved/public \\
  --lock /approved/binding-lock.json --runtime /existing/qualified/runtime \\
  --fresh-parent /existing/qualified/runtime/emergent13-campaign-one
```

Output is digest-only binding manifest and SHA, not a live activation manifest. Unit tests use eight structural copies of one unrelated unit fixture only, not eight new research cases. No actual case/operator/source file inspected during development. Date-dependent native system guard SHA from the isolated UTC28 strict mock is pinned as evidence; another date or launcher requires exact acceptance. The old controller remains fixed to #42 24-case design, private packet pins and previous trace schema; it cannot launch #13 unchanged. A later exact narrowly adapted, one-shot transport controller must preserve the existing corrected parser, provider/receipt guard, 512-admission total and dual ledger/evidence receipts, bind the above preflight, and await separate exact owner approval. Do not invoke any #42 activation command or reuse spent claims.

## Boundaries / readiness

Current component/config is offline-only. Qualified #42 OpenCode binary/shim/bwrap reused for the native mock, not its private operator cases or scoring. Pin and independently review this component and exact fresh case/score manifests, packet binding and actual common coordinator/relay caps (32 admissions/case, 512 overall, 900s wall, 420s idle, 262144 context, 32768 output, 9437184 tokens/case); the native config has 32 steps, not a complete live admission/settlement controller. Existing corrected relay route qualification is reusable only under a separately authorised exact, reviewed one-shot study launcher; **no activation path implemented or approved in this PR**. No claim of measured improvement, real safety or efficacy. A$0, no paid fallback, no retries or extra study arms, no changes to #12.
