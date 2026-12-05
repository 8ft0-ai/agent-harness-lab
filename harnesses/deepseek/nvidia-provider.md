# NVIDIA provider qualification (#2)

Status: **candidate offline test, not live-qualified**.

The native route is the preferred hypothesis. NVIDIA publishes the hosted Chat Completions endpoint at https://integrate.api.nvidia.com/v1/chat/completions and the model identifier nvidia/nemotron-3.5-lightning-30b-a3b (https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-5-lightning-30b-a3b-infer). Public model availability is not evidence of an individual free entitlement.

## Offline execution

The existing pinned headless workflow installs the exact release, checks the existing dependency digest, and runs provider-probe.mjs in the same pinned container without external networking. The probe configures the stock llm-pi-ai route against an in-process loopback HTTP fixture, with a synthetic credential reference, a single model, a conservative declared 32,768 context limit, and a 128-token output cap. Neither declared limit is a claim about the actual hosted model. A successful run must prove exact wire model identity, streaming, durable token accounting and terminal success. Missing credentials, rejected credentials, provider 503 and invalid protocol must fail closed. The probe checks one request maximum per contacted case. Fresh temporary home and session directories prevent ambient credentials and state. It sends no live provider requests, enables no paid fallback and publishes only synthetic evidence.

The candidate overlay is generated in the probe; its fields are derived from upstream provider documentation and must be accepted by the exact pinned runtime before use. No custom provider adapter is added. The full dependency lockfile remains unarchived.

## Live qualification (separate authorisation)

Only after offline tests pass, verify the actual model identity, free entitlement and permitted trusted execution route. Use the same stock route with the exact verified model, a validated context limit, the NVIDIA HTTPS base URL and a runtime-only credential reference. Verify model-specific reasoning controls and streaming usage against the actual endpoint; a local fixture cannot establish those semantics. Do not expose any live credential, full trace, or raw response to public CI. Disable additional model calls (including title generation), automatic retries and fallback. Use one synthetic request with a hard deadline and output cap; check exit, terminal event, actual request count, model, token usage and elapsed time. If any bound cannot be enforced, do not dispatch. Record only sanitised aggregate evidence. No hosted inference is authorised by this change. Native session continuation remains issue #3.
