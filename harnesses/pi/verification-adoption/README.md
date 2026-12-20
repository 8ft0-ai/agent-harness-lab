# Verification adoption and effectiveness — issue #6, prospective candidate
New separate cohort; preserve matched-pilot/v1 source and results. Eight tasks, three matched treatments, 24 fresh sessions. A: native read only; B: read plus verifier; C: identical verifier and an encouragement suffix (not compulsory). Four domains, two tasks each: revision-aware stock transfers, signed transaction aggregation, conditional priority DAGs, state-transition reconciliation. Reference vectors constructed prospectively by deterministic author-side reduction; independent reviewer must derive and check them separately before live inference. Verifier checks public constraints (subtotals, precedence/priority, state counts), reports violations without returning reference values. Scorer is a separate process and unavailable through the candidate's tool boundary. Development.json is a disjoint scripted fixture set; offline mode never dispatches evaluation cases.
Order: all six permutations plus ABC/BCA; each arm occurs 2–3 times at each position. Freeze order and all sources before live use. No live task selection or modification. All attempted and unrun cells retained; no replay. Budget-limited cells incorrect, unsettled/interrupted/unrun cells unknown. Pairwise matched differences, exploratory seeded paired bootstrap and exact discordance tests; no superiority claims from eight cases. Report raw arm adoption and observed denominators, correction after rejection descriptive only. Separate treatment effects from self-selection.
Use stock Pi 1.8.0, frozen existing dependencies, exact NVIDIA Lightning model, fixed native endpoint, existing isolated Docker. Per cell 6 requests, 4096 max output/request, 24576 reserved output, 32768 bytes/request, 12 tools, 300s elapsed, 90s request timeout. Aggregate 24 sessions, 144 requests, 589824 reserved output tokens, 4718592 request bytes, 7200000 ms session allowance. Zero retries and A$0/free-only, no fallback. Existing physical-attempt admission and settlement guard unchanged. No authorisation manifest supplied. Require exact source hashes and aggregate limits in separate owner manifest, independent acceptance and current free model catalogue confirmation. Actual billing not independently attested by configured prices.
Offline: run driver.mjs --offline NEW_RESULTS then grade.mjs NEW_RESULTS with existing frozen dependencies inside network-none non-root Docker; no credentials. Run grade.mjs alone for scorer/recovery checks. Prior results never overwritten. Draft qualification candidate, not launch-ready.

## File authentication candidate for #6

This revision replaces the live environment value with a file. It requires new
source hashes, independent review and a matching approval manifest. The earlier
pilot approval applies to the earlier revision. No catalogue preflight or
credential provisioning is implemented here.

Only after the manifest passes, the driver reads NVIDIA_API_KEY_FILE as an
absolute path to a private regular file owned by the process user. Use a trusted
read-only mount outside the workspace and results, mode 0400. Group or other
access, a final symlink or a simultaneous NVIDIA_API_KEY value fails closed.
The file must contain a single visible ASCII token of up to 4096 bytes including
an optional LF or CRLF terminator. The driver reads once per invocation and
uses stock Pi's in-memory runtime credential API. The read buffer is cleared.
JavaScript strings remain in process memory and cannot be reliably erased.
Offline modes do not call the file reader.

### Targeted test

With the locked dependencies from ../npm installed in a scratch directory,
copy only driver.mjs and file-auth.test.mjs beside node_modules. From that
directory on Linux with Node 24, run

    env -i PATH=/usr/local/bin:/usr/bin unshare --user --map-current-user --net node file-auth.test.mjs

The test creates its own cohort, dummy token and mock-only approval. It checks
13 invalid inputs before results creation and one synthetic authenticated
request to a fetch stub. A simulated HTTP 429 must stop the run with zero
retries. The test scans captured output and generated regular files for the
dummy token. It never runs a frozen task. The test provides no evidence of
account access, free eligibility or production mount permissions.

### Issue 6 continuation

The original pilot stopped after three attempted cells. Do not restart it.
See [the manual continuation](continuation.md) for the remaining 21 cells.
