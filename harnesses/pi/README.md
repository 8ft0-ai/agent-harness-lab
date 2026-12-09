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

Next: qualify separate workflow runs after distinct-runner CI passes; characterise interrupted runs and external effects; qualify NVIDIA separately only after explicit authority. Same-container process restart is not cross-run acceptance. No shared abstraction or benchmark duplication.

## Initial offline evidence

CI [48183550785](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48183550785), job 147892543691, head 50dbcab3db1f6f5ad80f871eec4985fed0003eb1: PASS. Two native processes in one network-none container, exactly two mock requests, prior assistant history replayed, same session ID and byte-identical committed prefix, extension event marker, 23 input / 7 output tokens per request (synthetic). Cleanup passed. Artefact 16228093174 archive SHA-256 82795f52940f9bd3aee14c5851af6b73a6e874b1838bbdc199acdd29bc35f20c; lock SHA-256 086f3e24ab779ce15f29486cfe832d925dfa2bd263fedf141b3be5f371c9322f. All 121 non-root entries have npm registry URLs and integrity fields. This is not live provider or cross-runner acceptance. Frozen-graph CI passed; independent review remains outstanding. No hosted inference authorised.

## Frozen-graph evidence

CI [48184115106](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48184115106), job 147894510775, head 970641d030e4b8a6d8fca8fb09ec5b4348738172: PASS. Both package digests matched before and after npm ci. Same-container native probe passed again with two requests and extension and cleanup success.

## Cross-runner qualification candidate

The permanent PR workflow retains the original same-container test, then seeds and restores on two separate hosted jobs. The seed exports only the synthetic native JSONL and a manifest; the restore uses a read-only transfer mount, fixed cwd, fresh home, exact workflow revision/run ID, distinct boot-ID digest, frozen dependency graph, native header identity and exact byte integrity. Five negative controls reject wrong revision, same runner witness, traversal, modified bytes and wrong native ID before a provider request. The restored process must replay actual prior assistant content on the wire, preserve the native ID and committed prefix, report synthetic usage and exit successfully. The boot-ID digest is a distinction witness, not hardware attestation. Cross-runner CI passed (see below). Separate workflow runs, interruption, external-effect reconciliation and live inference remain unqualified.

## Cross-runner evidence

CI [48192278561](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48192278561), head 419d5771333c31f6449fed4adc635f5689c0f657, PR merge revision 67e076e47e6871ee31621f32c4f63932fefecd8f: all three jobs passed. Seed 147923160306 and resume 147923494784 used distinct boot-ID digests, native schema v3, same session 01a2581c-728b-73bd-b84a-ca02ce536431, 3,014-byte checkpoint SHA-256 ca0fbe5386dcba27580f4167fc172bf8881ab39ba60eabd840f637aa2b3ed3df, appended to 3,807 bytes with exact prefix preserved. The wire history was user/assistant/user; one mock request per runner, 23 input and 7 output tokens per request, five negative controls and cleanup passed. Artefact 16230249497 expires after three days.

## Cross-workflow qualification candidate

A temporary same-repository PR replay restores the pinned historical checkpoint from CI 48192278561 in a distinct workflow run. It validates repository, workflow, event, success, source head, artefact identity and pinned checkpoint digest before restoring. The probe changes only the run-ID evidence field and scope label; dependency graph and substantive native restore assertions are unchanged. Historical replay is not same-revision permanent workflow acceptance. Once the workflow is integrated, dispatch without source_run, then dispatch at the same exact integrated revision with the successful seed run ID. The permanent path requires source event workflow_dispatch, exact head, same repository, same workflow, successful conclusion, nonexpired unique checkpoint and distinct run and boot witness. The explicit restore skips the normal probe and seed. Remove the temporary historical PR replay after evidence capture to avoid expired artefact failures. No cross-workflow PASS claimed until execution succeeds.
