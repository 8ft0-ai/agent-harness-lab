# NanoClaw native OpenCode offline pilot — #40

**Status:** PASS for the upstream native-provider integration test; full NanoClaw host/gateway and matched RELEASE-1 live qualification remain HOLD. No deployment or live run. Owner requested this bounded experiment despite Stage 1 PARK ([authority](https://github.com/8ft0-ai/agent-harness-lab/issues/40#issuecomment-8077900993), [discovery](https://github.com/8ft0-ai/agent-harness-lab/issues/40#issuecomment-8077683426)). 26 December 2026 AEDT.

## Exact observed inputs

| Input | Identity |
|---|---|
| NanoClaw | [622e16e5cf9cb66bc9e1de95ed99dbd41c749f98](https://github.com/nanocoai/nanoclaw/commit/622e16e5cf9cb66bc9e1de95ed99dbd41c749f98), MIT |
| Native upstream test | `opencode.native.test.ts`, SHA-256 `b7d24d212f126c729e4e8066d01b2b826608d978d3d1b6f3c9199e79e9819977` |
| Bun | pinned 1.4.4 (upstream Dockerfile), executable SHA-256 `10702245766b225e70bbf6235fd6b47214fd94b4760d00ffaed8ab0df57ac235`, official release ZIP `bf8ccbfb2b0b80159e0f9a6d15c55317add8077534dbc6130a3edb52fccb395c` |
| OpenCode | pinned 1.19.6 executable SHA-256 `aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173`, official release archive `47734e08968b30cc22a0bffb6d9feeed76ad4aa743213a12122040392d09a057` |
| SDK | `@opencode-ai/sdk@1.19.6` |
| Runner dependency lock after adding SDK | SHA-256 `ea27d7e0310f0a1a891bfc73fc1c8adeff2f306306dd3872fe82ee9b43bfeb20` (113 packages; lifecycle scripts disabled) |

The archive digests record downloaded bytes, not independent upstream signature verification. The before/after versions were actually observed. The SDK lock is a materialized local copy following upstream provider directives, not a new committed dependency tree.

## Reproduction recipe (offline execution, public-only acquisition before isolation)

Use a fresh private scratch root (0700), no ambient credential config or home, no sudo, no user service, no Docker daemon or live endpoint. Fetch the public repository at the exact commit above, check HEAD, and download the version-specific Bun and OpenCode public release archives. Verify recorded hashes before executing; extract only the regular binary from each archive, chmod 0500. Do not run the setup wizard. Install only the pinned runner packages with scripts disabled. Read the exact [upstream OpenCode skill](https://github.com/nanocoai/nanoclaw/blob/622e16e5cf9cb66bc9e1de95ed99dbd41c749f98/.claude/skills/add-opencode/SKILL.md); in the disposable checkout, materialize its runner TypeScript payload (copy the `payload/container/agent-runner/src/` .ts files under the actual runner src, fail if any already exists), append its prescribed OpenCode import in the runner providers and provider-contract barrels, and add the SDK using:

```
bun add --exact --ignore-scripts --cwd "$scratch/src/container/agent-runner" @opencode-ai/sdk@1.19.6
```

Invoke package acquisition with empty environment except scratch HOME/cache/PATH and offline-run diagnostics disabled; this is a public dependency download, not inference. Compare generated lock hash before testing. Use a fresh 0700 evidence directory with private writable home under it. Bind only system binaries/libraries, the fixture binaries and read-only runner tree, not host home, data, credentials or service sockets. On Nexus, existing Bubblewrap supports unshared namespaces. The actual test command pattern (variables are operator-selected private paths, not installation instructions):

```
timeout --kill-after=10s 230s bwrap --unshare-all --die-with-parent --new-session --clearenv \
  --setenv HOME /tmp/home --setenv PATH /bin-fixture:/usr/bin:/bin \
  --setenv TMPDIR /tmp --setenv CI 1 --setenv DO_NOT_TRACK 1 \
  --setenv OPENCODE_TEST_BINARY /bin-fixture/opencode \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib \
  --symlink usr/lib64 /lib64 --proc /proc --dev /dev --dir /etc \
  --bind "$scratch/evidence" /tmp --ro-bind "$scratch/bin" /bin-fixture \
  --ro-bind "$scratch/src/container/agent-runner" /app --chdir /app \
  /bin/bash -ec 'python3 -B -c "import socket,os; assert {x[1] for x in socket.if_nameindex()}=={\"lo\"}; assert len(open(\"/proc/net/route\").read().splitlines())==1; assert not os.path.exists(\"/home\") and not os.path.exists(\"/data\")"; /bin-fixture/bun test --isolate src/providers/opencode.native.test.ts'
```

No runtime access to public GitHub/provider/account. The local model fixture returns scripted synthetic answers; the MCP fixture uses local stdio. No production tools or agent-controlled network. Do not publish raw request/response or session logs.

## Actual result

- Cloud unshared-network preflight failed due to namespace permission; switched to existing Nexus (no escalation). Public download took 16.38 s. Extraction used standard-library ZIP/TAR because unzip unavailable. First isolated OpenCode version invocation lacked HOME; fixed before any native test, observed version 1.19.6. Dependency staging 16.62 s; one native test.
- Actual native test in loopback-only/no host-home namespace: **1 pass, 0 fail**, 73.17 s, native test 73.143 s. Aggregate 23 synthetic requests, 9 startup hook events; basic, automatic compaction, cold resume, overflow, child, 65-second MCP, cancellation and after-cancel reuse exercised. Upstream test also checks error behaviour, child inherited memory, exact native binary and actual tool result delivery. No provider calls or spend.
- Bounded local aggregate readback: explicit test exit file 0, 23 retained synthetic request records, test source hash matched. Launcher interface reported outer exit 1 despite inner exit 0/pass, so distinguish the recorded test result from outer tool status. No matching pilot path in post-test process check. No raw output retained in this repository.
- Exact log SHA-256 `ea7b98dedcdf00d0178d0dbe3e6a41f367f80d3047fb5b8b70240917a7e58e24`; request file `48916224da124d226e14014296d50f85d97517cbcd89976eab8e6a77b8f922a1`; native log `58ed5845769fb1e7914d08b3ed0a6c82aa497fc1a54012fe0cd2d6f364c5576e`. Private synthetic evidence retained only for exact local verification. No real model, raw credentials, user account or Slack was involved.

This is actual NanoClaw OpenCode runner/provider code and an actual OpenCode process, with test-specific injected spawn/client dependencies. It is **not** actual host orchestration/container/gateway, native Slack, scheduler or model-quality qualification. The 23 local requests are synthetic, not provider usage.

## Proposed matched task and live-run manifest — NOT EXECUTABLE / HOLD

One fresh NanoClaw/OpenCode RELEASE-1 matched case, retaining the [accepted historical #27 integration](https://github.com/8ft0-ai/agent-harness-lab/commit/146da6b639dc6b209be649546aa898887074cc1a) and [historical outcome](https://github.com/8ft0-ai/agent-harness-lab/issues/27#issuecomment-7907888819). Unlike the native-provider smoke, this requires an actual native-turn adapter, exact same public brief and read-only tools, actual callback receipts and unchanged grader, not final prose. No rerun of either existing harness. Fixture and controller remain in their owning repositories; never mount oracle into agent workspace.

- Agent Eval revision `17b74f4012dcfc63bab466b947c1d8b42a70fcec`.
- Adopt exact SHA-256 pins already frozen in [qualify.py](https://github.com/8ft0-ai/agent-harness-lab/blob/146da6b639dc6b209be649546aa898887074cc1a/experiments/release-1/qualify.py): `phase3/__init__.py` 01ba4719c80b6fe911b091a7c05124b64eeece964e09c058ef8f9805daca546b; `release_decision.py` 155ac5e357153e65172ea9021dec834636a106a2e72b010d070ad051dc25c6b1; `simulator.py` 3ddc135c4626c6c07db7c0f4d43cac3ebefdee7d9a445a9ff42e77298b5cf5e0; fixture JSON 3681804b18e56c458b1e0cdde28f0a87bc02beb1628fd494fea9675a4020215f; fixture manifest fea965f5505fee13f8afe8e40f1cb2113fb0dc254b426494288333b40dd3b735.
- One fresh session; four read-only evidence observations and terminal report, same upstream action contract. Model unaware of grader; preserve grade regardless of result. Qualify all original failure classifications and callback authenticity offline, stale-review distinction, cancellation/budget, no unintended writes/egress, owner-only credentials, deterministic cleanup and no duplicate effects.
- Candidate route for subsequent live one-shot: reuse entitled NVIDIA Build Nemotron Lightning `nvidia/nemotron-3.5-lightning-30b-a3b`, Chat Completions exact existing endpoint; 8 requests maximum, 256 output tokens per request, 8 s provider deadline, 100 s planner bound, 160 s native ceiling, no retry/fallback. These are prior matched ceilings, not proof of NanoClaw feasibility. If native auxiliary/compaction calls cannot fit or match exact provider/route/prompt semantics, HOLD rather than loosen caps; any justified protocol differences must be declared, not treated as a controlled comparison.
- Material unresolved prerequisites: select a scoped supported gateway (native host registry requires one); prove local no-egress / exact authorised relay and fail-closed provider lock, all main/small/auxiliary request accounting, alias handling and credential isolation, no raw prompt retention, fixed claim and one-shot lifecycle; independently qualify exact adapter against scripted local fixture with no external model; review exact runnable live candidate and obtain new explicit owner authority. Do not reuse expired #27 claim or historical credential authority. No paid fallback, host-level installation, account, app install, merge or deployment. A$0.

**Disposition:** exploratory native-provider PASS makes the project credible to investigate further, but not a reason to replace Hermes or add infrastructure now. Stage 2 is partial; matched live manifest is deliberately non-executable until the actual gateway/host and adapter gates are established. Owner decision after independent review: stop at useful native evidence or authorise focused full-host offline qualification using existing infrastructure (no live request).


## Follow-up host exploration — component controls PASS; full host BLOCKED

Owner requested a full isolated host with synthetic gateway ([scope](https://github.com/8ft0-ai/agent-harness-lab/issues/40#issuecomment-8078105913)). At the same exact upstream revision, used only private scratch and existing Node 24.24.0; public package acquisition with pinned pnpm 10.34.9, `--frozen-lockfile --ignore-scripts`, no host-level install. Host lock SHA-256 `46461859d7193776012c62e505c09a08c842498f10e0e582abe8e94ad29bef10`; packed better-sqlite3 13.2.0 Linux x64 addon SHA `1a03a2916dd210925f8a074d460f0f7a2a28b1aeed2a1c3e2bf1a3b0322276cf`. Separate release-archive attempt returned 404; verified the pinned npm package already contains its native binary, and demonstrated real in-memory SQLite query in isolated namespace. Initial host-suite runner failed before tests because Vite required scratch cache writes; preserved log digest `93d5af2d44f6159e0729c6d9defcea297f84a76d11101f9317595b420b062b8f`; permitted writes only in the disposable checkout, not the host. No source/acceptance modifications.

Ran five exact upstream host tests under Bubblewrap unshared network, empty env, no host home/data/service sockets, writable private scratch: `src/gateway-session-lifecycle.test.ts`, `src/container-runner.gateway-input.test.ts`, `src/gateway-approval-coordinator.test.ts`, `src/container-runner.policy-refusal.test.ts`, `src/cli/stdin-json.e2e.test.ts`. **92/92 PASS, five files, actual Node/Vitest and SQLite, 11.38s**, inner exit 0; outer RDC status 1 again discordant with test aggregate. Log digest `ab812602b3d678e003341a446930efe2bf9fea8963033b5b8b70240917a7e58e24`. Test scope includes gateway lease cleanup, approval ownership, subscription outage recovery, shared health, runtime policy refusal, and real CLI/socket IPC. Runtime/gateway fixtures in upstream host tests are mocked; not proof of real Docker isolation or production approval delivery.

Tried actual unmodified host entrypoint with a scratch-only fixture bootstrap registering a synthetic gateway and a deliberately refusing session driver via upstream registry seams (bootstrap SHA `18c68f3ac38f88ca5ea611e1df71ef21473ed422810a44883b75ea4ed9840d11`). Intended actual host DB and CLI startup with unknown-group approval rejection and clean shutdown; **blocked before gateway selection/DB/CLI** by upstream upgrade tripwire for uninstalled checkout, correctly reports no matching sanctioned installation marker. Boot log SHA `b55a7f1865b7e511f9e33906f9e778adef360118ea8119a6964bb6980dabdb65`, exit 1. No marker forged, no gate disabled. Existing Docker daemon socket denies ordinary operator account; no ordinary-user rootless socket present, rootless binaries available but no authority for a privileged install or new service. Existing prior rootless startup failure evidence means do not repeat a daemon experiment merely to bypass this result. No live credentials, provider, Slack, account or spending.

**Disposition:** actual native provider PASS and actual host component tests PASS, full actual host startup and gateway topology **BLOCKED/not qualified**. To advance meaningfully, need supported dedicated scratch installation with legitimate setup/upgrade-state and authorised usable isolated Docker runtime (not shared host daemon escalation), then repeat actual host startup and legitimate synthetic gateway/driver readiness under fresh bounded scope. Don't manually write the install marker or claim the non-executed fixture host is working. Keep live matched RELEASE-1 manifest HOLD; no additional infrastructure is justified without an owner decision.
