# Pi matched pilot — prospective protocol v1

Governing issue: #6. Scope: four tasks, eight isolated sessions. This is a feasibility experiment, not a population-level benchmark or an independent test of model intelligence.

## Question and intervention

Can the same stock Pi 1.8.0 model/harness solve bounded tasks more reliably when a deterministic task-specific verification tool is available? Arm A has only Pi's native read tool for task.json. Arm B adds verify_candidate, which checks public invariants but does not return the exact answer. Both arms get identical task instructions, input, prompt, model, sampling configuration, resource ceilings, and path restrictions. No mandatory verification instruction, no extra operator turns. The native model chooses whether to read or verify.

cohort.json fixes the prospective inputs and balanced execution order (AB, BA, AB, BA). Every run uses a fresh workspace, profile and session. No live task replacement, retries, or tuning after viewing results. The synthetic fixture scripts exercise mechanics only and do not count as scientific observations. These small author-created tasks are prospective but not proven absent from provider training data.

## Grading and interpretation

The final output must be a single JSON object with an exact values vector. grade.mjs is a separate deterministic scorer using manually derived reference answers, not the extension's invariants. An independent reviewer must verify the reference answers and controls before any live dispatch; author-created keys alone are not independent review. Score each pair, report B-only and A-only successes and the paired difference among evaluable pairs. Report all eight cells, operational failures and unrun cells. Budget-limited failures count as incomplete/incorrect; operationally unsettled responses are not silently imputed. With four pairs, use descriptive evidence only, no general superiority claim.

Secondary measures: completion, physical provider attempts, reserved output allowance, provider-reported and reconciled input/output tokens, native tool attempts, verification rejection-to-pass trajectory, elapsed time, blocked calls and unsettled attempts. Observed B-arm correction is not proof that A would not have self-corrected. Local zero price configuration is not billing evidence.

## Execution and proposed limits (NOT authorised)

Direct fixed NVIDIA endpoint, Nemotron Lightning 30B, no Agentctl, no fallback, no retries, no model-authored code. Existing free-endpoint policy remains binding. Pi and all tools run on Voyager in isolated Docker. Only task.json can be read; verification is deterministic. The live key stays host-local and must not be made available to tools or committed.

Proposed per cell: six physical requests, 4,096 maximum output tokens per request, 24,576 total reserved output tokens, 32,768 UTF-8 bytes maximum per request body, 12 tool calls, 300 seconds elapsed, 90 seconds request timeout. Eight cells: at most 48 physical attempts, 196,608 reserved output tokens, 1.5 MiB of request bodies and 40 minutes of session elapsed time (excluding setup). The body ceiling is not an exact input-token ceiling; report provider input counts, do not invent tokenizer precision. These proposed ceilings require explicit owner approval; offline synthetic values are not live authorisation.

Live execution requires a separate local operator approval manifest with exact source hashes, model, fixed endpoint, free-only confirmation and approved budget. This is a simple operator gate, not a secure attestation of billing. No approval manifest is supplied. The actual provider's streamed model identity and usage must reconcile with Pi's native assistant record; unknown or nonzero reported charge, mismatch, lost usage or transport failure stops the cohort. No automatic replay. Retain admitted attempts even if unsettled. Do not publish private credentials, prompt/response traces or local operating state.

## Offline acceptance

Use the existing frozen Pi package.json and package-lock.json and qualified SDK fetch injection. Run the driver with --offline and a new writable result directory inside a non-root read-only network-disabled container. The loopback server exercises the eight matched cells and quota, request ceiling, cancellation, wrong identity, missing usage and path-denial controls. Run grade.mjs separately against those results. Offline mock answers are scripted; a perfect mock grade establishes the scoring path only, not performance. Preserve the aggregate outcome and exact executable hashes. No live inference, merge or deployment without the separate applicable decision.
