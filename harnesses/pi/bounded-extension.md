# Pi bounded extension and autonomy qualification (#6)

## Question

Can stock Pi 1.8.0 load a task-specific native verification extension, use its feedback in a bounded multi-step task without a further operator prompt, and recover the native context after interruption? This is an execution-mechanism qualification, not a model-performance experiment.

## Prospective acceptance

- Reuse the exact frozen Pi npm dependency graph and Node container from #4; do not modify stock Pi or the existing qualification workflows.
- Load only the explicit fixture extension into a new isolated profile. Disable built-in tools, MCP, auto-loaded extensions, skills, prompt templates and context files. The verifier accepts one bounded integer and checks a fixed synthetic inventory total. It does not execute commands or access external resources.
- Normal arm: one RPC prompt, two native verification tool calls (reject 41, accept 42), then one terminal response. Exactly three mock requests.
- Recovery arm: after the first rejected candidate, hold the next mock request open; terminate the actual Pi process, verify the first result is durable, and explicitly resume the same session with a fresh profile. Require the original committed bytes, session identity, prior verification evidence, one correct tool result and final response. Exactly four observed mock requests, one deliberately unsettled.
- Verify the complete native settled assistant usage records against the three settled mock replies per arm (69 input and 21 output tokens). Do not impute usage to the interrupted request.
- Fail if an unexpected request, tool, incorrect result, missing history, malformed response, timeout or accounting discrepancy occurs. The loopback fixture refuses further requests and terminates the child on unexpected input. This is not a production provider quota mechanism.
- Run non-root, read-only filesystem, no network beyond container loopback, no credentials, bounded runtime/processes/memory, temporary workspace and explicit cleanup.

## Evidence status

Candidate implementation; actual stock-runtime CI has not yet been verified. Run the Pi bounded extension qualification workflow and inspect the terminal JSON evidence. The tool trajectory is scripted by a synthetic provider, so success establishes native tool/lifecycle integration and unattended multi-step mechanics only, not independent real-model reasoning or adaptation. Recovery is explicitly initiated, not automatic. This is a fixed assistant-authored fixture extension, not an extension authored or installed by the tested runtime.

No live inference, provider substitution, stock modifications, production self-modification, distributed locking, arbitrary extension execution or new infrastructure. The wider #6 research question remains open until results are independently reviewed and any real-model qualification is separately authorised. Actual billing remains untested.
