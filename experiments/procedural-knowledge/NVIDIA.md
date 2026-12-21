# NVIDIA transport qualification (#32)

**Offline fixture qualification only. Preparing this version does not authorise a live run.** This transport preserves the reviewed #33/34 cases, prompts, body bytes, order, native Pi tools, independent scoring and circuit breakers. It adds a fixed, trusted host-side NVIDIA relay for the same launcher.

## Isolation and transport

Pi runs one fresh bwrap mount and network namespace per cell, with no credential, host environment, or network interface other than loopback. In relay mode, its local HTTP proxy can reach only a new owner-only Unix socket at the fixed sandbox path; that socket is the only externally connected inode mounted in the cell. The host verifies the durable native admission, exact request hash, byte cap, model and bound before egress. The relay uses only TLS-validated HTTPS POST to `integrate.api.nvidia.com:443/v1/chat/completions` using the Python standard library. It will not follow redirects, change model, retry, discover models, use a proxy, or use another account or paid fallback. No provider body is copied into ledger entries. Every external open is journalled before the socket call and reconciled against native settlement and the exact upstream SSE terminal marker. Missing or mismatched identity, usage, egress or settlement pends the cell without a score, stops the schedule and preserves unrun cells.

Actual tool delivery is tied to parsed native messages: a preceding assistant native `read` call with its own ID and exact path, matched by an exact-byte tool result on a settled later provider request. This works independently of mock tool IDs. A catalogue-only arm C is not counted as read/delivered. Only the scripted mock is used for qualification; no real performance, quota, billing or checkpoint claims follow.

Fresh staging and watchdog follow [CAMPAIGN.md](CAMPAIGN.md). On the clean exact candidate checkout, exercise the host relay with a synthetic constructor at the HTTPS boundary:

```sh
python3 -B experiments/procedural-knowledge/nvidia-check.py \
    --runtime "$fresh_pi_dependencies" --expected-head "$exact_head"
```

The synthetic adapter uses the same process, broker/Unix socket, Pi request, response stream and scoring path, substitutes the external HTTPS constructor only, and sets the fixture credential only. It cannot open the real NVIDIA connection. This does not test NVIDIA server behaviour, public network/TLS connectivity, or the service-side quota and charge.

## Exact live boundary

Only after independent acceptance and separate explicit owner approval may the owner create `~/.local/state/agent-harness-lab/pi32-live/approval.json` in the owner-only (0700) physical state directory. Approval is owner-local and not a substitute for the recorded user decision. It requires exact kind `pi32-live-approval-v1`, mode `LIVE`, reviewed candidate and SHA-256 objects `sources` for `freeze.sha256`, `campaign-freeze.sha256` and `manifest.json`, exact pinned endpoint/model and credential selector `harness-lab-release-1-nvidia`, `cells: 24`, `provider_entitlement_verified: true`, `expenditure_aud: 0`, `paid_fallback: false`, and UTC start/expiry strings `not_before_utc` and `expires_utc` within an eight-hour admission window. This exact-route/account eligibility flag must reflect separately verified current evidence; it is not a billing guarantee or permission to make an inference probe. Synthetic/checker receipts, missing/expired/altered approval and arbitrary credential selectors are rejected before credential load. The fixed one-shot claim keys the canonical owner-local state by frozen campaign manifest, not mutable approval text, so a renewed receipt or new same-campaign code head does not permit a second run. Do not replace or remove that private state to rerun.

The only authorised credential source after approval is the existing owner-only encrypted credential for the fixed selector; the host process loads it with `systemd-creds decrypt --user --name=harness-lab-release-1-nvidia - -` after the irreversible one-shot claim. It is not passed to Pi, subprocess environment, logs, shell history or command arguments. No access to that real file occurred in offline qualification.

The required trusted-manual operator entry, **not to be run as part of this qualification**, is `timeout --signal=INT --kill-after=2s 355m python3 -B experiments/procedural-knowledge/campaign.py --nvidia-live --approval "$private_state/approval.json" --state "$private_state" --runtime "$fresh_pi_dependencies" --expected-head "$exact_reviewed_live_head"`. Direct Python invokes inner deadlines only. There is no automatic replay on timeout, rejects, missing data, credential failure or quota exhaustion.
