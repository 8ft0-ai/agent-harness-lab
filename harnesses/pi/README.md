# Pi qualification (#4)

Candidate: stock @earendil-works/pi-coding-agent 1.8.0. The initial successful run used Node v24.23.0 in the same pinned container image as DeepSeek. The exact lockfile and package manifest from that run are now committed under npm/. CI checks both SHA-256 digests before and after npm ci, with lifecycle scripts disabled. No dependency re-resolution is permitted.

The actual Pi CLI runs twice in an unprivileged network-none container with a synthetic loopback OpenAI-compatible streaming provider, isolated homes, no tools or MCP, and an explicit fixture extension. Acceptance checks RPC responses, terminal event, assistant content, synthetic usage, extension marker, same native session ID, exact committed prefix and two mock requests containing the expected conversation history. This initial probe uses no tools or external effects. Later offline extension-effect experiments are described below. No hosted inference, model effectiveness or actual provider billing is tested.

| Surface | DeepSeek 0.2.2-rc.5 (recorded #3 evidence) | Pi 1.8.0 (offline #4 evidence) |
| --- | --- | --- |
| Control | Native headless CLI/event stream | JSON-RPC stdin/stdout |
| Provider | Synthetic loopback; mediated NVIDIA Lightning in separate local containers | Custom OpenAI-compatible synthetic loopback; live provider unqualified |
| Extension/tool | Harness-specific plugins; native bash fixture | TypeScript lifecycle extension and explicit fixed extension tool |
| Continuation | Native v4 JSONL, canonical session path, exact cwd and ID | Native v3 JSONL, explicit session path, exact cwd and RPC ID |
| Separate runners/runs | Recorded offline passes | Separate runners and historical cross-workflow replay passed; permanent same-revision manual acceptance outstanding |
| Interruption | SIGKILL recovery and injected partial-row repair passed | SIGKILL during held response passed; torn-row repair not tested |
| Writer exclusion | Same-filesystem exclusion passed; distributed exclusion disproved | Same-filesystem and distributed exclusion unqualified |
| Effects | Native exactly-once disproved by fixed append/retry | Native exactly-once disproved; local fixed-operation idempotency prevents duplicate |
| Accounting | Recorded mediated usage; actual billing unverified | Synthetic usage mapping; actual billing unverified |

Comparison basis: [DeepSeek native-session record](../deepseek/native-session.md) at the reviewed base abb5dc8e9e0044530b4f227d0c07d44de892a278 (historical results, not a new DeepSeek experiment). These different interfaces support a shared conceptual checkpoint manifest, not yet a shared execution adapter. Retain harness-native control, provider and session paths; require a separate reconciliation layer for consequential effects and durable private storage for real state. Do not infer model performance from these fixtures.

Sources: https://www.npmjs.com/package/@earendil-works/pi-coding-agent and https://docs.pi.dev/latest/rpc-commands, https://docs.pi.dev/latest/cli, https://docs.pi.dev/latest/models-configuration, https://docs.pi.dev/latest/extensions; existing DeepSeek native-session.md.

Next: independent review, then owner-authorised integration and permanent same-revision cross-workflow acceptance. Qualify NVIDIA separately only after explicit authority. No shared abstraction or benchmark duplication.

## Initial offline evidence

CI [48183550785](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48183550785), job 147892543691, head 50dbcab3db1f6f5ad80f871eec4985fed0003eb1: PASS. Two native processes in one network-none container, exactly two mock requests, prior assistant history replayed, same session ID and byte-identical committed prefix, extension event marker, 23 input / 7 output tokens per request (synthetic). Cleanup passed. Artefact 16228093174 archive SHA-256 82795f52940f9bd3aee14c5851af6b73a6e874b1838bbdc199acdd29bc35f20c; lock SHA-256 086f3e24ab779ce15f29486cfe832d925dfa2bd263fedf141b3be5f371c9322f. All 121 non-root entries have npm registry URLs and integrity fields. This is not live provider or cross-runner acceptance. Frozen-graph CI passed; independent review remains outstanding. No hosted inference authorised.

## Frozen-graph evidence

CI [48184115106](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48184115106), job 147894510775, head 970641d030e4b8a6d8fca8fb09ec5b4348738172: PASS. Both package digests matched before and after npm ci. Same-container native probe passed again with two requests and extension and cleanup success.

## Cross-runner qualification candidate

The permanent PR workflow retains the original same-container test, then seeds and restores on two separate hosted jobs. The seed exports only the synthetic native JSONL and a manifest; the restore uses a read-only transfer mount, fixed cwd, fresh home, exact workflow revision/run ID, distinct boot-ID digest, frozen dependency graph, native header identity and exact byte integrity. Five negative controls reject wrong revision, same runner witness, traversal, modified bytes and wrong native ID before a provider request. The restored process must replay actual prior assistant content on the wire, preserve the native ID and committed prefix, report synthetic usage and exit successfully. The boot-ID digest is a distinction witness, not hardware attestation. Cross-runner CI passed (see below). Historical cross-workflow replay is recorded below; permanent same-revision acceptance and live inference remain outstanding.

## Cross-runner evidence

CI [48192278561](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48192278561), head 419d5771333c31f6449fed4adc635f5689c0f657, PR merge revision 67e076e47e6871ee31621f32c4f63932fefecd8f: all three jobs passed. Seed 147923160306 and resume 147923494784 used distinct boot-ID digests, native schema v3, same session 01a2581c-728b-73bd-b84a-ca02ce536431, 3,014-byte checkpoint SHA-256 ca0fbe5386dcba27580f4167fc172bf8881ab39ba60eabd840f637aa2b3ed3df, appended to 3,807 bytes with exact prefix preserved. The wire history was user/assistant/user; one mock request per runner, 23 input and 7 output tokens per request, five negative controls and cleanup passed. Artefact 16230249497 expires after three days.

## Cross-workflow evidence and permanent path

CI [48207320666](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48207320666), head 366ff1cfbb479d3ce52cf63eaa85cb401790d83b, cross_run job 147974396772: PASS. Historical source run 48192278561, artefact 16230249497, archive digest f0dbc807da4d59ecb08a2cce8cbe56ecd98ade7059578f1643f1e7569a0273a5. The pinned 3,014-byte checkpoint digest ca0fbe5386dcba27580f4167fc172bf8881ab39ba60eabd840f637aa2b3ed3df matched; same native ID 01a2581c-728b-73bd-b84a-ca02ce536431 resumed on a distinct boot witness to 3,807 bytes, digest 9f204c2cb35f4a1a1f96302d5ac96e6916bed350c78c5b6eeb520abefc1ea3e0. Original prefix preserved, one mock request with user/assistant/user history, 23 input and 7 output synthetic tokens, five negative controls and cleanup passed. All four CI jobs succeeded. Temporary historical replay is removed from permanent workflow; no reliance on expiring historical artefacts remains.

After independently reviewed, owner-authorised integration, manually dispatch the workflow without source_run and then dispatch again at the exact integrated commit with the successful seed run ID. Source must be a successful workflow_dispatch run of the same repository and workflow at the same revision, with one nonexpired checkpoint. Explicit restore skips probe and seed. The historical replay does not substitute for this permanent same-revision acceptance.

## Interruption qualification candidate

A separate offline probe completes a native seed turn, starts a second turn and holds its synthetic provider response. The supervisor observes the request, confirms no terminal agent event, sends SIGKILL to the native process and waits for exit. It inspects the original session bytes, records whether the interrupted user turn was durable, rejects any unexpected completed assistant turn and starts a fresh Pi process on the same session with an explicit recovery prompt. The mock provider verifies the original conversation and whether interrupted user content is retained; acceptance requires the same native ID, exact pre-crash prefix, preserved post-crash bytes, successful terminal response and three total local requests. This does not assert automatic replay, concurrent writer exclusion, torn-write repair or exactly-once effects. No external tools or hosted inference. CI passed (see evidence below).

## Interruption evidence

CI [48208193909](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48208193909), job 147977360790, head 54660bc92ac4a398035ff92d33a4f80dfb468d10: PASS. Same native session 01a2587f-1c52-7291-8736-7d1347f0716b; seed 3,018 bytes, post-SIGKILL 3,248 bytes, recovery 4,041 bytes. Seed digest 2d4f847d5cf99b7a6783ac54957054f06daff338ac0dde8d20a1d43a36649d84; interrupted digest 0d8fbbecea15b05f3d27056c6a4d68ed3a96d05444665e8b3a71c02b5eff2b35; recovered digest 2b07e209371307d9c546ece8a5827d7213a3e550ff3ba5c22e9b088a06a688a0. Interrupted user message durable, no completed interrupted assistant turn, exact prefixes preserved. Three mock requests, recovery wire history user/assistant/user/user, terminal stop and synthetic 23 input/7 output tokens. Same-runner and cross-runner regressions passed; manual cross_run skipped as intended.

## External-effect qualification candidate

A separate native RPC probe uses a single explicit Pi extension tool with fixed synthetic operation fixture-001 and no built-in tools. Two arms each complete a seed, execute the fixed local effect and hold the tool response, observe the effect without a committed tool result, kill Pi, then explicitly request the same semantic operation with a different call ID on a fresh process and the same session. The raw arm appends to a disposable file; the guarded arm uses exclusive creation of a fixed operation receipt that is itself the effect, treating an existing matching receipt as already applied. The fixture records both attempts, verifies native call/result history, prior session bytes and final effect counts (two versus one). Four mock requests per arm, no external system or arbitrary command execution. This is a local idempotency demonstration, not a distributed transactional protocol or evidence of automatic retry. CI passed (see evidence below). Native exactly-once is disproved for the raw counterexample, not established by successful session recovery. Source for extension API: https://docs.pi.dev/latest/extensions.

## External-effect evidence

CI [48212983982](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48212983982), job 147993643243, exact head b287e688813b3b58f832e61394c421535f5fdcce: PASS. Probe, seed and resume succeeded; cross_run skipped intentionally (manual-only).

| Arm | Native session | Attempts | Effects | First result absent at crash | Retry result committed |
| --- | --- | ---: | ---: | --- | --- |
| Raw | 01a2589f-54a5-7115-b668-df3fcacff6d6 | 2 | 2 | yes | yes |
| Idempotent | 01a2589f-58d9-71a0-9df0-ea330c910de4 | 2 | 1 | yes | yes |

Raw seed/crash/final SHA-256: e0ed41af99dbedb6daf372821e8b08b9dd3b4dbd7b76297a861fd4e8f38a829c / 44d3d3817646eb496da525f6054355229e93c99fdaec638f51befefca390eba7 / 89e4a831c31c2e8cbe0f765f7d597952b6d350a323fd5c53cc9b6434ef5978f4.

Idempotent seed/crash/final SHA-256: 0fa55ad002f385482a4d6397b1ac04a5d4575389d229d5bdf8aa99567aa96674 / 619b6a7b2cec37e2cbfbc075585fdbab0401b96a4fa052b3a9ebff00e193340b / 0b058b830d9edf7d1e2861ee9e1e67286bf148862460138ddeae495e49da978d.

Four loopback requests per arm, same session identity and committed prefixes, distinct tool call IDs and successful explicit recovery. The guarded arm's exclusive-create receipt is itself the effect; this is not a general transaction protocol, power-loss durability test or distributed idempotency proof. Native exactly-once is false in the tested raw retry scenario. No automatic replay asserted.

## Consolidated qualification disposition

Offline implementation and historical qualification evidence are ready for fresh independent review, not merge approval. Dependency graph, actual RPC, local provider, lifecycle and tool extension, synthetic usage, same-container recovery, separate-runner transfer, historical cross-workflow replay, interrupted execution and external-effect counterexample/local guard passed. The final evidence-only documentation revision requires its own exact-head CI. Permanent cross-workflow acceptance must run after integration using an explicit successful source run at the exact integrated revision. Same-filesystem writer exclusion, distributed exclusion, torn writes, mid-stream response interruption, other crash windows, provider compatibility and actual billing are not qualified; no scientific superiority claim. No live inference or expenditure authorised. Do not close #4 until the applicable acceptance decision and remaining scope are resolved.
