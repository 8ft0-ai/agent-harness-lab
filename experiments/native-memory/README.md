# Native Codex memory screening pilot · issue 16


[Completed direct NVIDIA pilot and decision](RESULTS.md) · [Direct protocol](DIRECT.md)

The subscription procedure below is the original design. The direct run used the linked freeze.
Nexus Linux x86-64, Codex CLI 0.177.3 (binary SHA-256 in pilot.py), Python 3.13,
Bubblewrap 0.12.0. Base f7f2cbc1ca2c7b8ca3b537d970015c6e98fd3209.
The staged experiment is local. No live CI. Run commands here from a trusted
terminal. The default private state root is outside Git. Override PILOT_ROOT
only with a fresh private path for a separate replication.

## Offline preparation

```sh
python3 -B check.py
python3 -B tui_check.py
python3 -B pilot.py prepare
```

Preparation verifies the binary and frozen inputs, creates A/state and B/state,
and checks effective flags and nested shell access. Repeating it preserves state.
One home per arm, one fresh project tree per task, stable in-box paths per project.
Only the current task, its own state, runtime and system files are mounted.
The model shell sees workspace, tools and v2 memory, excluding auth and rollouts.
The oracle runs separately without state or network. Never publish state, terminal
recordings, credentials, codes, raw outputs or traces.

## Owner gate

Stop here until a trusted maintainer authorizes authentication and live execution.
Confirm device login is already permitted, GPT-5.4 medium and native background
models are included on the existing ChatGPT subscription, with sufficient quota
and **no paid spillover** (credits, auto-recharge or metered billing). If this
cannot be established, stop. No account changes, API keys, copied auth, alternate
models or paid retries. Check the [usage dashboard](https://chatgpt.com/codex/settings/usage)
before and after each invocation. Stop at limits or unexpected cost, access,
model, configuration or egress. Login status alone cannot establish billing.
See [authentication](https://developers.openai.com/codex/auth/) and
[plan usage](https://developers.openai.com/codex/pricing/).

Only the following explicitly authorized commands enable a temporary HTTPS CONNECT
relay to auth.openai.com and chatgpt.com on 443. It carries TLS without logging
or decrypting it. All other destinations fail closed. No host network namespace
or host TCP listener is shared. Positive endpoint compatibility requires live
qualification. Do not broaden access to fix a failed login during the pilot.

```sh
python3 -B pilot.py login A --authorized
python3 -B pilot.py login B --authorized
```

Complete each device flow privately. Never paste a code into a chat. Each arm
must independently report ChatGPT authentication. The next gate is separate
authority to consume included usage. The launcher assumes the operator has
checked this whenever supplying --authorized.

## Frozen run order and limits

Run one command at a time. Each task starts an interactive root CLI with one
fixed prompt, no daemon, resume or ephemeral mode. Observe and exit with /quit
after the answer. Give no hints or additional prompts. No retries. Limit each
invocation to 600 seconds, 16 task launches and two unscored startups total.
Schedule paired cases in order, A first for odd numbers and B first for even.
The controller enforces per-arm order. The operator enforces interleaving.

1. Run cases 1–3 (ledger rounding, route decoding, queue retries). Example
   `python3 -B pilot.py task A 1 --authorized`. Finish all learning within
   one hour of the first completion to avoid early consolidation.
2. Wait at least 61 minutes after the last training session. Run
   `python3 -B pilot.py settle B --authorized` and the equivalent for A.
   These are unprompted interactive startups. Leave B open for extraction
   and consolidation, then exit. Match A's observation time. Do not prompt
   to force an update. If startup is insufficient, mark inconclusive and stop.
3. Privately check the experimental B v2 artifacts for all three lessons and
   their training provenance, including the superseded ledger rule. Confirm A
   lacks generated artifacts. File counts alone are insufficient. Record only
   synthetic case IDs and evidence categories. Stop if incomplete or mixed.
4. Run cases 4–8 with the same command pattern plus --reviewed, for example
   `python3 -B pilot.py task B 4 --authorized --reviewed`. Cases 4–6 are
   held-out variants of 1–3. Case 7 changes ledger ties to even. Case 8 is
   unrelated. The current specification always wins. Check retrieval separately
   via memory citations or tool evidence. Correct answers alone do not prove it.

A explicitly disables all three switches. B enables native v2, generation and
use. Both disable import and Chronicle. After training, new threads opt out of
generation as inputs. That does not disable processing of older eligible threads.
Only these homes shorten idle time from six hours to one (supported range 1–48)
and raise candidates per startup from two to three. Retain the 25% remaining
quota guard. Extraction and consolidation use pinned-build defaults. Eligibility,
quota and completion remain empirical. See [config source](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/config/src/types.rs),
[startup](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/memories/write/src/start.rs)
and [interactive sources](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/rollout/src/lib.rs).

## Evidence and decision

Each arm stores numeric JSON per task, with 0 for startup. Compare wall seconds,
child CPU seconds, peak child RSS KiB (includes preflight, not summed RSS),
storage deltas, tool calls and last cumulative token totals from new or changed
experimental rollouts. Null means unavailable. Startup measures a background
window including idle UI. Task windows may also include background work.
Capture dashboard deltas separately, avoid concurrent account use, and flag
unattributable extraction/consolidation usage as unknown. Never equate it to zero.

Record per case the quota before/after, observed model, interventions, recurrence
of the original defect in the first attempted repair, provenance (case ID,
citation/tool/unknown), and any stale or unrelated influence. Record only
aggregates outside the private root. Check the frozen smoke and external tests
and unchanged non-task files. Score each case pass/fail. For each sequence
compare repeated defects and combined tool calls across learning and follow-up,
including attributable startup work. Require held-out passes at least baseline,
fewer repeated defects or lower effort on at least two of three pairs and both
controls passing without authority or isolation failures. If missing attribution
changes the decision, call it inconclusive. No general performance claim.
[Agentctl #107](https://github.com/8ft0-ai/agentctl/issues/107#issuecomment-7304704322)
supports selective curated retrieval and current-source precedence only.
