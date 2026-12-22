# NVIDIA transport qualification (#32)

**Offline fixture qualification only. Preparing this version does not authorise a live run.** This transport preserves the reviewed #33/34 cases, prompts, body bytes, order, native Pi tools, independent scoring and circuit breakers. It adds a fixed, trusted host-side NVIDIA relay for the same launcher.

## Isolation and transport

Pi runs one fresh bwrap mount and network namespace per cell, with no credential, host environment, or network interface other than loopback. In relay mode, its local HTTP proxy can reach only a new owner-only Unix socket at the fixed sandbox path; that socket is the only externally connected inode mounted in the cell. The host verifies the durable native admission, exact request hash, byte cap, model and bound before egress. The relay uses only TLS-validated HTTPS POST to `integrate.api.nvidia.com:443/v1/chat/completions` using the Python standard library. It will not follow redirects, change model, retry, discover models, use a proxy, or use another account or paid fallback. No provider body is copied into ledger entries. Every external open is journalled in a separate unmounted host directory before the socket call and reconciled against native settlement. The relay buffers at most 16 MiB of each upstream response and validates the complete stream before forwarding any byte: strict JSON/usage/frame shapes, one standalone final `[DONE]`, and raw/decoded/reassembled credential-reflection rejection. No content is forwarded if validation fails. Upstream generation and host validation are included in active elapsed time, but Pi receives the validated response after upstream completion, not as an incremental live stream; time-to-first-token is not a supported endpoint. Missing or mismatched identity, usage, egress or settlement pends the cell without a score, stops the schedule and preserves unrun cells.

Actual tool delivery is tied to parsed native messages: a preceding assistant native `read` call with its own ID and exact path, matched by an exact-byte tool result on a settled later provider request. This works independently of mock tool IDs. A catalogue-only arm C is not counted as read/delivered. Only the scripted mock is used for qualification; no real performance, quota, billing or checkpoint claims follow.

Fresh staging and watchdog follow [CAMPAIGN.md](CAMPAIGN.md). On the clean exact candidate checkout, exercise the host relay with a synthetic constructor at the HTTPS boundary:

```sh
bwrap --unshare-net --die-with-parent --bind / / --dev /dev -- \
  python3 -B experiments/procedural-knowledge/nvidia-check.py --runtime "$fresh_pi_dependencies" --expected-head "$exact_head"
```

The synthetic adapter uses the same broker/Unix socket, Pi request, response stream and scoring path and explicitly injects a fixture constructor and credential. There is no default host factory; the actual HTTPS factory is accepted only on the separately approved live path. Both offline modes and the qualification parents require an outer OS loopback-only namespace in addition to per-cell isolation. The checker also applies a nested namespace on each child; these gates prevent mistakes like the earlier [offline transport incident](NVIDIA-INCIDENT.md). This does not test NVIDIA server behaviour, public network/TLS connectivity, or the service-side quota and charge.

## Cached-token settlement

The host rejects malformed cache counts and any cache read/write sum exceeding the raw prompt count before forwarding. A native request settles only if the two cache buckets exactly match the valid provider fields, native uncached input plus both buckets equals raw prompt tokens, and native output, total, identity, and allowed stop reason all agree. Per-arm accounting still sums raw provider input and output; no category is counted twice and no billing inference follows. Fixed receipt diagnostics store only known stop enums, predicate codes and numeric counters. Provider safety stops remain unscored. A passing offline check does not identify the earlier live stop's cause or permit reopening its spent claim.

Run focused stock Pi parity/negative fixtures (including two native reads before the decisive response) with the same kernel-isolation wrapper:

```sh
bwrap --unshare-net --die-with-parent --bind / / --dev /dev -- \
  python3 -B experiments/procedural-knowledge/nvidia-parity-check.py --runtime "$fresh_pi_dependencies" --expected-head "$exact_head"
```

## Historical exact live boundary (v1 — retired)

The first v1 live campaign is spent and the successor disables its live path. For a separately approved prospective continuation of six untouched cases, use [CONTINUATION.md](CONTINUATION.md); the instructions below document the original historical protocol only.

Only after independent acceptance and separate explicit owner approval may the owner create `~/.local/state/agent-harness-lab/pi32-live/approval.json` in the owner-only (0700) physical state directory. Approval is owner-local and not a substitute for the recorded user decision. It requires exact kind `pi32-live-approval-v1`, mode `LIVE`, reviewed candidate and SHA-256 objects `sources` for `freeze.sha256`, `campaign-freeze.sha256` and `manifest.json`, exact pinned endpoint/model and credential selector `harness-lab-release-1-nvidia`, `cells: 24`, `provider_entitlement_verified: true`, `expenditure_aud: 0`, `paid_fallback: false`, a fresh independently verified and recorded `owner_decision_ref` matching `slack:<channel-id>:<message-timestamp>`, and UTC start/expiry strings `not_before_utc` and `expires_utc` within an eight-hour admission window. A syntactically valid local reference is not authority: verify the actual owner's approval in that conversation before creating the local receipt. Offline tests use a mocked reference and produce no real receipt. This exact-route/account eligibility flag must reflect separately verified current evidence; it is not a billing guarantee or permission to make an inference probe. Synthetic/checker receipts, missing/expired/altered approval and arbitrary credential selectors are rejected before credential load. The fixed one-shot claim keys the canonical owner-local state by the fixed governed ID `agent-harness-lab-32-pi-procedural-knowledge-live-v1`, not head, manifest or approval text, so a renewed receipt or changed candidate/manifest does not permit a second run. Do not replace or remove that private state to rerun.

The only authorised credential source after approval is the existing owner-only encrypted credential for the fixed selector; the host process loads it with `systemd-creds decrypt --user --name=harness-lab-release-1-nvidia - -` after the irreversible one-shot claim. It is not passed to Pi, subprocess environment, logs, shell history or command arguments. No access to that real file occurred in offline qualification.

The required trusted-manual operator entry, **not to be run as part of this qualification**, is `timeout --signal=INT --kill-after=2s 355m python3 -B experiments/procedural-knowledge/campaign.py --nvidia-live --approval "$private_state/approval.json" --state "$private_state" --runtime "$fresh_pi_dependencies" --expected-head "$exact_reviewed_live_head"`. Direct Python invokes inner deadlines only. There is no automatic replay on timeout, rejects, missing data, credential failure or quota exhaustion.
