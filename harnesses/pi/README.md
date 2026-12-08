# Pi qualification (#4)

Candidate: stock @earendil-works/pi-coding-agent 1.8.0. Initial PR qualification uses the same pinned Node container image as DeepSeek, checking Node >=22.19. Dependency acquisition disables lifecycle scripts, generates a lockfile from the exact top-level version, then uses npm ci. Review and commit the accepted lockfile before permanent qualification; initial runs can resolve different transitive versions.

The actual Pi CLI runs twice in an unprivileged network-none container with a synthetic loopback OpenAI-compatible streaming provider, isolated homes, no tools or MCP, and an explicit fixture extension. Acceptance checks RPC responses, terminal event, assistant content, synthetic usage, extension marker, same native session ID, exact committed prefix and two mock requests containing the expected conversation history. No real inference, model effectiveness, external effects or billing are tested.

| Surface | DeepSeek (existing qualification) | Pi candidate (pending) |
| --- | --- | --- |
| Control | Native headless CLI/event stream | JSON-RPC stdin/stdout |
| Provider | Synthetic loopback and mediated NVIDIA | Custom OpenAI-compatible model configuration |
| Extension | Harness-specific plugins | Explicit TypeScript lifecycle extension |
| Continuation | Native v4 JSONL; exact cwd and session ID | Explicit session path and RPC state |
| Accounting | Recorded mediated usage | Synthetic provider usage mapping |

Sources: https://www.npmjs.com/package/@earendil-works/pi-coding-agent and https://docs.pi.dev/latest/rpc-commands, https://docs.pi.dev/latest/cli, https://docs.pi.dev/latest/models-configuration, https://docs.pi.dev/latest/extensions; existing DeepSeek native-session.md.

Next: obtain CI evidence; freeze the exact dependency graph; qualify distinct disposable runners and separate workflow runs with allowlisted hashed checkpoint and verified source-run/revision identity; characterise interrupted runs and external effects; qualify NVIDIA separately only after explicit authority. Same-container process restart is not cross-run acceptance. No shared abstraction or benchmark duplication.

Status: implementation candidate, not acceptance evidence. No hosted inference authorised.
