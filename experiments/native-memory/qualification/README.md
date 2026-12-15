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
