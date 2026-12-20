# Issue 6 follow-up, circuit breakers v1

This is a new 24-cell study. Preserve the original attempts and claim.
Use the same ordered cohort, Pi 1.8.0, prompts, model, direct Lightning
endpoint, temperature, tool access, frozen grader and free-only account as
the prior hosted segment at b8d415280bfc5901d53b536e2a6c6461b06338af.
Use the new manual launcher on main once. No automatic retries, replacement,
paid route or fallback. A transport, quota, identity, accounting or credential
failure stops the study. An unsettled attempt remains unknown.

Use the [NVIDIA API maximum](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/apireference)
of 32,768 output tokens per call, with a 512 KiB input body guard inside the
model's 1M context configuration. Break at 30 requests per session, 30 minutes
per session, five minutes per request, 300 tools or the third consecutive
identical tool invocation. Retain raw evidence only on the disposable runner.
Do not start another cell after 300 minutes of study time. Allow up to 330
minutes including the final cell under a 355-minute job backstop. At most 720
requests, 23,592,960 reserved tokens and A$0.

## Prospective comparison

Compare completion, limit activation and frozen accuracy (limited counts as
incorrect, unknown excluded) against the original 24 attempts. Also compare
cells 4–24 against the original GitHub-only segment to reduce host confounding.
Report per-arm results, actual usage and the count of correct sessions exceeding
the old 4,096-token response limit. Other old thresholds were six requests,
12 tools, 32 KiB per request, 90 seconds per request and 300 seconds per session.
Peak time covers admission to assistant settlement, an approximation of request
duration. These are descriptive comparisons. The historical receipt lacks
task-level pairs, several limits changed and generation is stochastic. A response
over the old limit demonstrates truncation risk, not a known counterfactual score.

## Numeric public receipt

Each array gives the following fields in order. Identify task and arm by the
one-based index into cohort.json order. Missing metrics are zero placeholders
for interrupted or unrun cells. Token counts reflect settled requests.

    index status correct cause requests tools verifier_calls rejected_calls
    rejected_then_correct input output peak_output elapsed_ms peak_request_ms
    peak_body_bytes reserved first_http unsettled_attempts

Status codes from zero are complete, budget_limited, unsettled, interrupted,
not_run. Cause codes from zero are none, length, request_ceiling, tools,
repetition, session_timeout, request_timeout, request_bytes, provider_http,
elapsed_limit. Operational errors can have no breaker cause. The first HTTP
status is zero when unavailable. The grading step runs offline.
