# Offline Codex bridge check

This test only exercises local protocol translation and request validation.
Use the same Linux prerequisites as the parent pilot. Supply the unmodified
[NVIDIA bridge](https://github.com/NVIDIA/SkillEvaluator/blob/5efcbacc3f4022b0786b4a97c7eacb90ad5ca7d3/src/skillevaluator/tier3/harbor/nvidia_build_bridge.py)
pinned by [Agent Runner](https://github.com/8ft0-ai/agent-runner/blob/33833f7d4580fe10c80a0bc2e75abf676254b095/scripts/install-screen-cli.sh)
and the [Agentctl validator](https://github.com/8ft0-ai/agentctl/blob/9376260c2a0a98e7551c0f1f95f78556dbb52baa/src/agentctl/inference_mcp.py).
From the parent experiment directory run

```sh
python3 -B qualification/run.py /path/to/nvidia_build_bridge.py /path/to/inference_mcp.py
```

The launcher checks all three digests. It mounts only disposable state and
workspace directories plus the required code and runtime in a private network
namespace. The bridge's transport callback validates translated requests against
the local MCP contract, then returns scripted replies regardless of validation.
Exit zero means the probe observed both requests and the foreground reply.
Read the printed verdicts for compatibility. No upstream or live MCP call occurs.

## Observations on Codex 0.177.3, 15 December 2026

- The interactive CLI accepted the scripted response. Native v2 startup
  issued a request matching the [consolidation prompt](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/memories/write/templates/memories/consolidation_v2.md).
  This does not demonstrate that any lesson was learned.
- The local validator accepted a synthetic tool-free control. It rejected
  both actual translated tool lists with `tools_schema`. All 28 foreground
  and 7 consolidation tool names were outside the three-name allowlist.
- Translating a synthetic request with and without the strict
  [v2 extraction schema](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/memories/write/src/phase1_output.rs)
  produced identical requests. The provider would receive no schema constraint.
- The [startup guard](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/memories/write/src/guard.rs)
  permits startup when the Codex backend quota is unavailable. Setting 25%
  alone cannot enforce a free provider's remaining quota.

Do not route the frozen pilot through this path. No live provider entitlement,
end-to-end extraction, consolidation quality or retrieval was tested. The two
owner-authenticated arms remain separate from this disposable test.

## Direct NVIDIA follow-up · 15 December 2026

The same offline command now compares the unmodified translator with a
process-local override for the exact strict v2 schema. The override maps
Responses `text.format` to Chat Completions `response_format.json_schema`.
It leaves ordinary text requests unchanged. The probe rejects a non-strict
schema, a different schema and an empty name. It checks eight synthetic
response classifications without retaining content.

Codex 0.177.3 passed a scripted JSON round trip with `exec --ephemeral
--output-schema`. This tests the extraction wire format only. A separate
interactive run exercised a synthetic `exec_command` call, matching tool
result and continuation, plus a startup consolidation request. No learning
history was supplied. The original MCP tool restrictions still apply.

### Separate live diagnostic

A trusted operator used the pinned bridge translation in a disposable offline
namespace and a host-side HTTPS client for one synthetic request to NVIDIA
Build. The operator confirmed free-tier access. The model catalog listed
`nvidia/nemotron-3.5-super-vl-120b-a12b`. The client sent a short synthetic
path-parsing lesson, the strict two-string schema, low effort and a maximum
of 512 output tokens. No tools, alternate model, retries or paid fallback.
The [provider reference](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/apireference)
lists none, low and high effort. The frozen pilot specifies medium. This
diagnostic used low for the extraction check only.

| Observation | Outcome |
| --- | --- |
| HTTP and elapsed time | 200 in 3.59 seconds |
| Reported tokens | 43 prompt, 457 completion, 500 total |
| Combined response check | Failed |
| Remaining allowance | Unverified. No rate-limit headers observed |

The first diagnostic grouped model identity, finish reason and decoded
output validation. The raw reply was discarded. The precise failure is
unknown. The eight-way classifier was added afterwards and tested only with
scripted inputs. It cannot identify the earlier failure retroactively.

**Decision**. Keep the direct route out of the scored pilot. Future qualification
needs an attributable valid response, a compatible frozen effort setting and
a way to enforce the remaining allowance across shared use. No real native
memory generation or retrieval result was obtained. The authenticated
subscription profiles and frozen inputs were unchanged.

## Live native qualification · 15 December 2026 AEDT

**BLOCKED before scoring.** Base `12753ca0cd51d1780713f5e4cb3fb8b549cf44b2`,
same Codex 0.177.3, bridge digest and schema mapping as above. The three
frozen inputs passed `sha256sum -c freeze.sha256`. No protocol refreeze,
scored tasks or changes to the authenticated arm configurations.

### Bounded direct probes

The owner-confirmed free endpoint advertised the requested model. Each
independent synthetic probe used the same lesson and schema as above, a
512-token completion cap, no tools and no automatic retries. All three
returned HTTP 200 with the accepted provider alias.

| Effort | Prompt | Completion | Seconds | Finish | Check |
| --- | ---: | ---: | ---: | --- | --- |
| low | 43 | 472 | 5.34 | stop | v2_fields |
| low, field inspection | 43 | 512 | 4.39 | length | reasoning present, no answer |
| none | 43 | 79 | 0.72 | stop | valid |

On the first repeat the raw JSON decoded but failed the exact two-field,
nonblank-string check. The translated result failed the same check. This
isolates a provider output failure under the diagnostic criterion. It does
not identify which field failed, distinguish a blank string from a schema
violation or establish the cause of the earlier discarded reply. The
second probe exhausted its local output cap. Setting the provider's
supported effort to `none` produced two nonblank strings before and after
translation. One pass cannot establish reliability.

### Interactive evidence

Private operator commands were `python3 -IB direct_check.py --metadata`,
then `python3 -IB {direct_check,field_probe,none_probe}.py --one-free-diagnostic`
(one script per invocation) and `python3 -IB host.py MODE` for each mode
below. These names document the local run. The repository contains only
the offline replay. No credentials, live launcher, traces or raw answers
are included.

A new unscored home used the pilot's isolated Linux runtime, v2, one-hour
idle setting, 25% guard and the same model for interactive, extraction and
consolidation calls. The process-local transport set `reasoning_effort=none`
and disabled upstream streaming. Only a host-side client could contact
the fixed NVIDIA endpoint. It serialized calls with five seconds between
responses and subsequent requests, checked model and usage, and stopped
on errors. The interactive budget was 24 calls total, 131,072 request bytes
and 2,048 completion tokens per call. Probes above are separate.

1. `learn` ran a synthetic verification script and reported its current tag.
   Startup also completed a consolidation job with zero extracted lessons.
   That alone cost 108,365 tokens.
2. `settle` opened an unprompted interactive CLI after over 61 idle minutes.
   No provider call or extraction row appeared in 65 seconds.
3. `neutral` started a fresh interactive thread with a trivial acknowledgement
   task. Native extraction produced a valid v2 response. The job completed
   and stored a 406-character summary containing the verification command.
   Consolidation remained pending. The pinned [state runtime](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/state/src/runtime/memories.rs#L23)
   enforces a six-hour cooldown after successful consolidation.
4. `phase2` started another neutral thread after that cooldown. Native
   extraction also summarized the earlier neutral turn. This is a potential
   confound for any revision that introduces prompted observation sessions.
   The host stopped at 24 successful calls before another upstream request.
   The consolidation job ended in error. Neither summary was marked selected
   for phase 2. The training summary matched its source thread ID. No fresh
   retrieval check was run because consolidation did not complete.

| Interactive workload | Requests | Input tokens | Completion tokens | Total | Provider seconds | Tool calls requested |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Foreground including neutral turns | 5 | 56,366 | 106 | 56,472 | 10.38 | 2 |
| Extraction | 2 | 4,040 | 180 | 4,220 | 2.64 | 0 |
| Consolidation including empty startup | 17 | 159,497 | 2,563 | 162,060 | 48.42 | 27 |
| Total | 24 | 219,903 | 2,849 | 222,752 | 61.44 | 29 |

Seconds sum HTTPS request durations excluding connection setup, local pacing,
tool execution and idle waits. The three separate probes used 1,192 tokens.
The local cap was reached without a provider quota error. No rate-limit
headers established remaining shared allowance. Local request limits cannot
verify the 25% shared reserve.

### Disposition

Both independently authenticated arms passed ChatGPT identity checks via
the isolated app-server preflight (`python3 -B quota.py AB models`). Both
had a window below 25%. Neither complete 13-entry catalog including hidden
models offered GPT-5.4 medium. No substitute, paid fallback or extra spend.

Keep #16 open and #17 in draft. Direct scoring needs completed lesson
consolidation, fresh retrieval provenance, enforceable shared headroom and
a revised freeze accounting for the effort, startup trigger and cooldown.
Subscription scoring requires both quota and model gates to clear and a
viable observation schedule. Zero of 16 scored sessions ran. Held-out
correctness, repeated errors, comparative effort and both controls remain
unmeasured. No benefit or harm estimate follows from this qualification.
