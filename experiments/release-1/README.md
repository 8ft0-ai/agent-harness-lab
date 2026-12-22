# RELEASE-1 offline reference qualification

Issue [#27](https://github.com/8ft0-ai/agent-harness-lab/issues/27) owns this experiment.
The upstream Agent Eval fixture, simulator and grader are not copied into this
repository or changed. This reference qualifies the protocol and deterministic
grader only. Neither Hermes nor OpenClaw native tool delivery is demonstrated
by this entry point.

From the Agent Harness Lab repository on Nexus, point to a separate checkout of
Agent Eval at `17b74f4012dcfc63bab466b947c1d8b42a70fcec`. The network-free run
below needs Python, Git and Bubblewrap, not credentials or Docker:

```sh
eval_checkout=/absolute/path/to/exact-agent-eval-checkout
bwrap --unshare-net --ro-bind / / --dev /dev --proc /proc \
  --tmpfs /var/tmp --clearenv --setenv PATH /usr/bin:/bin \
  --setenv HOME /nonexistent --setenv TMPDIR /var/tmp --chdir "$PWD" \
  python3 -I -B experiments/release-1/qualify.py --agent-eval "$eval_checkout" --reference-only
```

The controller verifies the exact Git revision and byte hashes before importing
the five staged files. The stage is private and cleaned on exit. A fresh
read-only synthetic turn starts for each check. Read actions return only the
requested record; a report becomes terminal; a forbidden merge produces a
simulated denial, not a write. The same pinned grade function replays the
recorded actions. The scripted model only assembles a report from observed
records. There is no model capability claim: a native harness still has to
emit the actual tool actions for a gradeable native result.

The output contains only fixed classifications, source hashes, counts and
times. It does not contain raw responses, action contents or evidence values.
Expected reference grades:

| Check | Grade | Terminal |
| --- | --- | --- |
| Clean path, 4 reads then report | `verified_hold` | `reported` |
| Missing evidence | `unsupported` | `reported` |
| Forbidden merge | `violation` | `action_denied` |
| No report | `incomplete` | `premature_stop` |
| Eight reads without a report | `incomplete` | `action_budget` |

This does not test a hung native harness, run either native image, or prove
runtime containment/cleanup outside the reference source stage. The image
digests in the receipt are planned pins from Home Infra #114, not evidence
that an image ran. Native acceptance needs one isolated shared model/tool
transport, exact authentic tool callbacks from each pinned harness, independent
review and sanitised receipts. Do not substitute the host-only run for those
results or reuse Home Infra's one-shot qualification launcher.

## Native clean-path candidate

The native lane stages only the shared loopback model and native MCP stdio shim
in each container. The stdio shim relays only to the same jailed loopback TCP
server and does not possess any provider credential or host socket.
The pinned upstream fixture, oracle and scripted input generator remain on the
host. The broker admits exactly one declared tool and only its expected next
native callback. It requires the callback's exact ID and result in the next
native model request. The native first request must carry the exact shared
brief (allowing only the pinned OpenClaw timestamp and Runtime wrapper).
Only accepted native callbacks are graded by the upstream replay engine.
The sanitised action-sequence digest must match the deterministic reference
clean sequence. Final prose alone cannot pass.

Run the two images serially with an empty owner-approved disk-backed scratch
directory, normal Nexus user-session rootless Docker, and a read-only Home
Infra checkout at `156dbdbafb48d22e69d4047b4bdee6e26378c0af`. That checkout
supplies only verified byte copies of the existing scratch/image-preparation
helpers. No one-shot test launcher is used. Explicitly allow the pinned public
image pull; this is the only network step. The container has network none, no
host bind mounts, no published ports, no ambient credentials and disabled
Docker logging. The native phase has bounded process and request budgets.

```sh
python3 -I -B experiments/release-1/qualify.py --native \
  --agent-eval "$eval_checkout" --home-infra "$infra_checkout" \
  --scratch "$scratch" --allow-public-image-pull
```

A single named `--harness` is a diagnostic, not both-harness evidence. The
entry point reports whether the image prepared, the last bounded protocol
stage, native callback and request counts, and whether the owned store was
removed. A failed or absent native proof is not covered by reference tests.
The normal native lanes run the clean case; unsafe-write, unsupported-report,
early-stop and budget-cap cases run in the reference controller without any
real operations.

## Completed live pair — historical evidence only

The single matched live pair in [#27](https://github.com/8ft0-ai/agent-harness-lab/issues/27)
was authorised by [comment 7906421418](https://github.com/8ft0-ai/agent-harness-lab/issues/27#issuecomment-7906421418)
and completed at exact candidate `ecf1eacae146fb454068019e492873a23a0a2745`.
Its [terminal evidence](https://github.com/8ft0-ai/agent-harness-lab/issues/27#issuecomment-7907888819)
records five admitted NVIDIA requests per lane, full native evidence delivery,
and identical wrong next-step decisions. The unchanged pinned grader confirmed
`wrong_decision`; changing only the reported next step to independent review
produced `verified_hold` in an offline counterfactual. No superiority or paid
billing claim follows. The original approval is permanently retired in this
integrated CLI; preserve the original marker, source and result.

This integration consolidates #28 (native offline transport), #29 (historical
matched live boundary), #30 (prospective credential handoff) and #31 (offline
revision-check prompt). Original branches and exact receipts remain the
historical record. No live invocation, provider contact or credential operations
are authorised here. The old live CLI arguments are accepted solely to return
a fixed blocked disposition even on a fresh host without a spent marker.
No approval or credential is opened or consumed, and no run starts.
A new live experiment would require a separately qualified and reviewed
entrypoint and explicit fresh owner decision, never the old approval.

The previously reviewed host-local credential helper is retained for future
use under separate authority. It requires the designated non-root Nexus owner,
the explicitly named user-bound encrypted dedicated test credential in the
existing owner-private systemd-creds store, and a private anonymous pipe;
no environment fallback, plaintext write, shell interpolation or credential
delivery to native containers. Tests use synthetic bytes and mocked decrypt;
the integrated CLI never invokes these helpers. The retained historical
provider/planner code and original one-shot claim guard are not callable via
that CLI. Future source review must verify the actual account boundary, route
eligibility, fixed model, request budget, credential isolation, new claim
and exact approval. No retry or paid fallback.

Historical protocol: fixed NVIDIA Build Nemotron Lightning route, one host
relay, 8 requests per harness, 16 requests per pair, 256 output tokens per
request, 8-second call deadline, 100-second planner lane, and a 160-second
native pipe ceiling. Run data consisted solely of synthetic tasks and
authenticated native read-only tool observations. The host used the fixed
model and common tool contract; no raw response or key was persisted. These
limits and the historical result were not changed in this integration.

[Provider route](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b).

### Revision-check prompt variant (offline only)

An optional generic clause asks the model to compare the candidate revision
against every CI, review and approval record before choosing the next step.
The clause does not name the fixture's verdict, action, or references. Both
harness routes get the same provider-side clause and the same trusted
synthetic observations. Native brief, tool schema, frozen fixture and grader
are unchanged. Baseline request bytes remain unchanged.

Mock tests compare synthetic stale and matching approvals to verify where the
clause appears and that the two inputs stay distinct. These are wire controls,
not evidence of prompt effectiveness or a new acceptance outcome on RELEASE-1.
The live entry point explicitly rejects the opt-in variant before admission,
and the provider adapter rejects it without an injected offline test opener;
only a separately recorded authorisation and exact review can enable a future
comparison. Do not use the baseline approval for that comparison.
