# Procedural knowledge delivery (#32)

**Offline qualification only. Live evaluation is HOLD / NOT RUN.** This experiment asks whether stock Pi's native skill delivery improves on the same curated procedure supplied directly. It does not test memory, more tools, model upgrades or autonomous deployment.

## Frozen prospective design

Eight synthetic, held-out **engineering gate decisions** (not eight broad classes of agentic work) × three arms = 24 fresh sessions. These cases and the isolated stockroom transport example are new to this experiment; the #6 inventory/grouping/ordering/reconciliation cohort is not reused. The compact verification checklist generalises #6's deterministic cross-checking and Emergent #5's curated procedures rather than embedding answers, record IDs, or system-specific rules. Cases include competing revisions or contexts, disagreeing records, a tie with a differing state, missing or pending evidence, and decision precedence. Calibration/transport use only the disjoint stockroom mock; there is no live estimate of case difficulty or ceiling risk.

- **A:** exact base prompt. **B:** base prompt, a blank line and the exact operative bytes of the skill. **C:** exact base prompt; Pi discovers the skill natively from the isolated profile's `skills/evidence-check/SKILL.md`. The metadata is only name and description. No forced read or skill mention in the prospective prompt. The same stock `read` tool is present in all arms; C has one extra readable document, not an extra tool.
- A fresh profile, workspace and agent; Pi 1.8.0 native SDK, Node 24.24.0, one nominated NVIDIA Lightning route, temperature 1 and thinking off. No context files beyond the task, memory, compaction, shell, MCP, writes or other tools. Salience and position cannot be made identical: C includes a native catalogue and may incur a read and subsequent request, which are part of the treatment. Effective reuse across harnesses or lower maintenance costs are not assessed.
- Fixed task order and all six arm permutations used, plus two extra permutations with no shared positions (each arm appears 2–3 times in each position). No retry, substitution, reordering or outcome-based tuning. No live warmup or rehearsal on this cohort. Commit the source hashes, verify them and the exact reviewed Git revision before activation; never mount the grader, oracle, other tasks, raw provider traces or previous session state in the agent process.
- Record separately: skill available in isolated profile, Pi discovered/catalogued on the wire, native invocation attempted, exact bytes successfully received by the provider in a tool message, and externally assessable application. The last means a strict correct gate-by-gate output with no contradictory ID, and **does not prove** the skill was read or caused the result. No hidden reasoning or self-reported confidence as evidence.

## Measurement and interpretation

The primary outcome is independently verified exact correctness (decision and named gate IDs). An external scorer must have no exposure to treatment while evaluating answers; do not include the arm or catalogue in the scoring input. The grader looks only at the answer and frozen reference; aggregation attaches task/arm and resource fields afterwards. Record all 24 assignment IDs with status complete, limited, no-score or unrun and a reason for any non-completion. Operational no-score is not a wrong model answer; a malformed completed answer is wrong. Report assigned and gradeable denominators, both/only/neither paired outcomes, paired-complete contrast and assignment yield, and disclose any missingness. Preserve actual input/output token totals, total active elapsed time and tool calls; include costs of unsuccessful attempts if accounted for. Do not report per-success cost if usage is incomplete or there were no verified successes. Report admitted/reserved budgets separately, retaining any unresolved physical attempts as unknown.

C−B is the primary delivery contrast; B−A and C−A estimate the knowledge and practical skill contrasts. Treat all as exploratory with eight matched tasks, one provider route and no stochastic replication. Do not claim superiority or infer model quality from an offline probe. If all 24 sessions are complete and reconciled, no contamination occurred, and C loses none of B's successes, a provisional skill signal requires ≥2 C-only paired wins, or identical pass vectors with ≥15% fewer total tokens per verified success and ≤10% higher active time per verified success; the latter additionally requires observable native body delivery for each verified C success. Assess B−A as a knowledge signal using no lost A successes and ≥2 B-only wins. If direct guidance helps but the skill does not, prefer direct guidance. If both help, consider retaining the procedure without assuming native delivery or portability benefits. Null/mixed/incomplete results do not justify adoption or another campaign. Diagnose any invocation failures first; do not silently convert C into forced skill execution.

## Offline reproduction

From the repository root on Debian 13 x86_64, using Node 24.24.0 and bwrap, stage only exact existing public Pi dependencies to a fresh directory (preparation contacts the dependency registry; the qualification itself has no network):

```sh
root=$(mktemp -d)
cp harnesses/pi/npm/{package.json,package-lock.json} "$root/"
(set -e; cd "$root"; sha256sum -c /dev/stdin <<'LOCK'
d7b94e17527d6231d819e1aa7b0ec6a4663fad62bf092466567477444f4a2cff  package.json
086f3e24ab779ce15f29486cfe832d925dfa2bd263fedf141b3be5f371c9322f  package-lock.json
LOCK
npm ci --ignore-scripts --no-audit --no-fund)
sha256sum -c experiments/procedural-knowledge/freeze.sha256
bash experiments/procedural-knowledge/qualify.sh "$root"
python3 experiments/procedural-knowledge/grade.py --self-test
rm -rf -- "$root"
```

The offline command has no live path: a restricted, credential-free mount namespace, no external network interfaces, only mount-selected probe files, bounded loopback SSE, no hosted dispatch and isolated in-memory sessions. The mock can request a native skill read **only to test wiring**. It verifies exact A/C and B wire prompts, C's native catalogue before any read, actual native task read results, absence of skill body when C does not invoke, exact skill bytes on the next wire turn when C invokes, a denied off-task read, and exact physical request/usage settlement counts. The disconnected grading check independently derives all eight expected outputs from fixture policy and checks the frozen oracle and paired accounting. Expected outputs are published synthetic protocol data, but must never be observable to the agent.

## Live boundary and evidence

`manifest.json` freezes the schedule, environment constraints, result accounting, route and maximum envelope. #6's completed 24-session larger limits and [Agent Eval #114](https://github.com/8ft0-ai/agent-eval/issues/114) justify the prospective circuit breakers, not a prediction of cost or a requirement to consume the ceilings; no historical rerun or score change. Source: [Lab #6 closeout](https://github.com/8ft0-ai/agent-harness-lab/issues/6#issuecomment-7896307428), [Lab #6 frozen breaker design](https://github.com/8ft0-ai/agent-harness-lab/blob/fc7f634751326e5174b76c378828302f75b06bf7/harnesses/pi/verification-adoption/breaker-study.md), [Emergent #5](https://github.com/8ft0-ai/emergent/issues/5).

Before any live experiment: independently accept the exact design and fixture references; add/qualify the trusted manual live transport with parity to these treatment conditions, verifiable isolation/usage/limits and an exact one-shot source-bound launcher; independently accept the resulting exact revision and operator entitlement evidence; obtain separate owner launch authority. Consume no paid or fallback route. Check route/account eligibility explicitly; the public route ID is not a model-weights attestation. Provider/accounting/route/permission/transport failure stops the campaign; reconcile completed, limited, unknown and unrun rows before making claims. No raw trace, credentials or operational paths are published.
