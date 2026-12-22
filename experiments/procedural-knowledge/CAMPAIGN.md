# Source-bound campaign launcher, offline qualification (#32)

This is the same session, request-admission, usage settlement and grading path intended for a later campaign, exercised through stock Pi's NVIDIA OpenAI Chat Completions adapter against a scripted loopback server. This command selects the original credential-free synthetic mode. The separately gated adapter in [NVIDIA.md](NVIDIA.md) is not used by this command. A live campaign remains HOLD / NOT RUN.

## Reproduce

On Nexus (Debian 13 x86_64, Node 24.24.0 and bwrap), prepare fresh Pi 1.8.0 dependencies using the pinned `npm ci --ignore-scripts` instructions in [README.md](README.md). Use a clean detached checkout at the exact reviewed successor, not a mutable branch reference. The launcher checks the actual governing and execution bytes against committed Git blobs before claiming a launch; a clean status or self-consistent mutable checksum is not enough. Git replacement objects are disabled for these checks; the grader is loaded from verified committed source, not the Python bytecode cache. Start the command from an independently trusted reviewed checkout: these checks are not a defence against replacing the launcher itself or an adversarial host. Only public dependency staging may contact the registry; the run does not. Debian's existing npm cache is sufficient for `npm ci --offline --ignore-scripts --no-audit --no-fund` where staged.

```sh
bwrap --unshare-net --die-with-parent --bind / / --dev /dev -- \
  python3 -B experiments/procedural-knowledge/campaign-check.py --runtime "$fresh_pi_dependencies" --expected-head "$exact_head"
```

This launches the actual campaign through its CLI, checks the full frozen 24-cell order, then starts independent synthetic fault rehearsals bound to their own scenario. The reported scope is native plumbing and deterministic accounting, not performance: scripted answers do not count as experimental evidence. Compare receipt counts under each control, not wall-clock time or synthetic token metrics.

To inspect one local rehearsal with retained private ledgers:

```sh
state=$(mktemp -d)
timeout --signal=INT --kill-after=2s 355m bwrap --unshare-net --die-with-parent --bind / / --dev /dev -- \
  python3 -B experiments/procedural-knowledge/campaign.py --offline \
  --state "$state" --runtime "$fresh_pi_dependencies" --expected-head "$exact_head"
```

The outer GNU timeout in this required operator command enforces the 355-minute supervisor backstop plus a two-second hard-kill grace. Direct Python calls enforce the inner campaign/session deadlines, not that outer watchdog. Offline modes also refuse to start unless the host process itself has only the loopback interface; the bwrap prefix above is required for the offline manual command. The checker applies it to every offline invocation, in addition to the separate per-cell namespaces. Qualification tests the same watchdog with a shorter allowance while a scripted stream is held, and checks descendant termination and preservation of the one-shot journal. Use the same owner-only state directory for the same binding; the claim is an atomic directory creation bound to revision, source hashes, lock, mode and fault scenario. A duplicate launch exits before another cell and leaves the original unchanged. The claim is never recycled on timeout, error or success. The offline test harness uses a separate temporary state and cleans it; the manual entry point retains synthetic ledgers and the scored closeout until the operator removes its private state. This is an owner-local rejection within a state root, not a distributed lock or a guarantee against copying/deleting state. After an abnormal machine stop, retain the claim and journal, do not replay, and reconcile its durable prefix manually.

## What is compared

The parent sends only the current fixture, its exact user prompt and the C-only skill over bounded sandbox stdin. The sandbox verifies the input bytes and materialises them only in its private tmpfs, so a hard watchdog interruption cannot leave a host input staging directory. Native A/C prompts match; B adds the identical operative procedure body. Only C mounts the skill package, then Pi's stock isolated resource loader announces it without forcing invocation. Every cell gets a new process, mount and network namespace, empty home, workspace, in-memory session and the same single native read tool. The scorer, oracle, other fixtures, git checkout and host profile are not mounted into the cell. The fake model sometimes chooses to read the C skill to exercise genuine invocation and exact-byte delivery; other C cells qualify the catalogue-only path. Prompt shape, model ID, exact local URL, POST method, output cap, tool list, provider frame identity, stream usage receipt and native assistant settlement are checked.

## Failure and accounting

Each admission is fsynced before the socket call. Ledger events distinguish reservation, mock receipt, HTTP status, provider-reported input/output usage, and native completion. Qualification returns settled totals and separately counts missing/unsettled attempts; they are not assigned fake tokens or an answer. A provider failure, unknown model/usage or effective-route mismatch stops the remaining schedule. A model-side circuit breaker with fully accounted physical requests preserves that cell as limited and advances the schedule. Each of the 24 assignments receives a complete, limited, no-score, or unrun row; unrun is not a wrong result. The manual entry point retains exact private outputs and sanitized structured receipts, not raw provider streams. Synthetic receipt numbers do not establish actual traffic usage, account billing, eligibility duration, quota headroom, or a model checkpoint.

## Remaining live work

A future, separately reviewed revision must bind the same launcher to an independently confirmed free route via a minimal trusted egress opener, an isolated credential supply path, an exact owner launch receipt and a distinct single-use live claim. The NVIDIA path must preserve the same payload, response identity, usage/stop and native delivery contract. Keep the model tool process isolated from credentials and other sessions; no paid fallback or automatic replacement on quota failure. Verify current account eligibility and exact response identity before launch; the route is planned as free per owner attestation, not a billing or checkpoint attestation. No live model requests, hosted work, credential changes, merge, or production changes were made by this qualification.
