# Pi bounded extension and autonomy qualification (#6)

## Question

Can stock Pi 1.8.0 load a task-specific native verification extension, use its feedback in a bounded multi-step task without a further operator prompt, and recover the native context after interruption? This is an execution-mechanism qualification, not a model-performance experiment.

## Prospective acceptance

- Reuse the exact frozen Pi npm dependency graph and Node container from #4; do not modify stock Pi or the existing qualification workflows.
- Load only the explicit fixture extension into a new isolated profile. Disable built-in tools, MCP, auto-loaded extensions, skills, prompt templates and context files. The verifier accepts one bounded integer and checks a fixed synthetic inventory total. It does not execute commands or access external resources.
- Normal arm: one RPC prompt, two native verification tool calls (reject 41, accept 42), then one terminal response. Exactly three mock requests.
- Recovery arm: after the first rejected candidate, hold the next mock request open; terminate the actual Pi process, verify the first result is durable, and explicitly resume the same session with a fresh profile. Capture the committed bytes before termination and require byte-identical history immediately after termination and the same exact committed prefix following restoration; also require session identity, prior verification evidence, one correct tool result and final response. Exactly four observed mock requests, one deliberately unsettled.
- Reconcile the entire native assistant ledger, in order, against the settled provider requests. Require exact count and full usage records, including zero cache/reasoning tokens and locally calculated zero synthetic cost; reject missing, additional, mismatched or unexpected records and fields. Preserve the held request with null usage, without imputing tokens or billing.
- Fail if an unexpected request, tool, incorrect result, missing history, malformed response, timeout or accounting discrepancy occurs. The loopback fixture refuses further requests and terminates the child on unexpected input. This is not a production provider quota mechanism.
- Run non-root, read-only filesystem, no network beyond container loopback, no credentials, bounded runtime/processes/memory, temporary workspace and explicit cleanup.

## Evidence status

Observed stock-runtime evidence: executable revision `e9131e77b121f2b750429949200a8156b8c7e37c`, [qualification run 48258963922](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/48258963922), job 148147654563, SUCCESS (9 December 2026).

| Arm | Requests | Settled assistant records | Known input/output/total tokens | Unsettled | Negative controls |
| --- | ---: | ---: | --- | ---: | ---: |
| Normal | 3 | 3 | 69 / 21 / 90 | 0 | 8/8 |
| Recovery | 4 | 3 | 69 / 21 / 90 | 1 | 13/13 |

The recovery arm preserved all 3,793 committed bytes; pre-termination, immediately post-termination and restored-prefix SHA-256 each equalled `53231dd025a71970dbbb7b0a8091078d5fa33f96d9607da07b3a1c0f1678c270`. Native usage matched settled request indices 0, 1, 2 (normal) and 0, 2, 3 (recovery); recovery index 1 remained unsettled with null usage. Each settled record contained 23 input, 7 output, 30 total, zero cache and reasoning tokens, and locally computed zero fixture cost (`totalFromProvider: false`). This is not an actual provider invoice.

All 21 negative-control executions rejected for their intended reasons: missing, extra and extra mismatched assistant records; missing, altered and unexpected native usage; altered provider usage; missing or altered history at termination and restoration; imputed held usage; and unexpected extra HTTP requests (400, separately recorded, no usage). Controls exercise the acceptance validators on deliberately altered evidence and the actual fixture request boundary; they are not 21 additional end-to-end Pi executions. Both positive arms passed and cleanup succeeded. A first correction run exposed the native reasoning and cost-provenance fields; the corrected implementation explicitly reconciles them without changing the fixture provider ledger.

The final documentation-only revision must also pass exact-head CI. Independent re-review is outstanding.

 The tool trajectory is scripted by a synthetic provider, so success establishes native tool/lifecycle integration and unattended multi-step mechanics only, not independent real-model reasoning or adaptation. Recovery is explicitly initiated, not automatic. This is a fixed assistant-authored fixture extension, not an extension authored or installed by the tested runtime.

No live inference, provider substitution, stock modifications, production self-modification, distributed locking, arbitrary extension execution or new infrastructure. The wider #6 research question remains open until results are independently reviewed and any real-model qualification is separately authorised. Actual billing remains untested.
