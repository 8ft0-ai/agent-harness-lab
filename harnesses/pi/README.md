# Pi qualification (#4)

Candidate: stock @earendil-works/pi-coding-agent 1.8.0. The initial successful run used Node v24.23.0 in the same pinned container image as DeepSeek. The exact lockfile and package manifest from that run are now committed under npm/. CI checks both SHA-256 digests before and after npm ci, with lifecycle scripts disabled. No dependency re-resolution is permitted.

The actual Pi CLI runs twice in an unprivileged network-none container with a synthetic loopback OpenAI-compatible streaming provider, isolated homes, no tools or MCP, and an explicit fixture extension. Acceptance checks RPC responses, terminal event, assistant content, synthetic usage, extension marker, same native session ID, exact committed prefix and two mock requests containing the expected conversation history. No real inference, model effectiveness, external effects or billing are tested.

| Surface | DeepSeek (existing qualification) | Pi (initial mock qualification passed) |
| --- | --- | --- |
| Control | Native headless CLI/event stream | JSON-RPC stdin/stdout |
| Provider | Synthetic loopback and mediated NVIDIA | Custom OpenAI-compatible model configuration |
| Extension | Harness-specific plugins | Explicit TypeScript lifecycle extension |
| Continuation | Native v4 JSONL; exact cwd and session ID | Explicit session path and RPC state |
| Accounting | Recorded mediated usage | Synthetic provider usage mapping |

Sources: https://www.npmjs.com/package/@earendil-works/pi-coding-agent and https://docs.pi.dev/latest/rpc-commands, https://docs.pi.dev/latest/cli, https://docs.pi.dev/latest/models-configuration, https://docs.pi.dev/latest/extensions; existing DeepSeek native-session.md.

Next: verify CI against the frozen dependency graph; qualify distinct disposable runners and separate workflow runs with allowlisted hashed checkpoint and verified source-run/revision identity; characterise interrupted runs and external effects; qualify NVIDIA separately only after explicit authority. Same-container process restart is not cross-run acceptance. No shared abstraction or benchmark duplication.

## Initial offline evidence

CI [48183550785](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48183550785), job 147892543691, head 50dbcab3db1f6f5ad80f871eec4985fed0003eb1: PASS. Two native processes in one network-none container, exactly two mock requests, prior assistant history replayed, same session ID and byte-identical committed prefix, extension event marker, 23 input / 7 output tokens per request (synthetic). Cleanup passed. Artefact 16228093174 archive SHA-256 82795f52940f9bd3aee14c5851af6b73a6e874b1838bbdc199acdd29bc35f20c; lock SHA-256 086f3e24ab779ce15f29486cfe832d925dfa2bd263fedf141b3be5f371c9322f. All 121 non-root entries have npm registry URLs and integrity fields. This is not live provider or cross-runner acceptance. Frozen-graph CI and independent review remain outstanding. No hosted inference authorised.
