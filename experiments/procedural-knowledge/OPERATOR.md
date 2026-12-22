# One-command offline Pi campaign qualification

This future-only operator convenience invokes the existing #32 checkers unchanged. It
does **not** launch live inference, create approvals or claims, read a prior live
receipt, alter credential management, or require new service infrastructure.
The original standalone commands and accepted run evidence stay unchanged.

On Nexus, from a separately reviewed checkout containing this wrapper, pass a
trusted **clean exact campaign checkout** and its full reviewed Git revision:

```sh
bash experiments/procedural-knowledge/operator-qualify.sh \
  /absolute/path/to/clean/campaign-checkout "$exact_reviewed_head" --continuation
```

Omit `--continuation` only when qualifying the original 24-assignment **synthetic**
checker suite; it is not a live or replay selector. The continuation option requires
the corresponding reviewed checkout and will not manufacture a missing manifest.
The old live campaigns and their one-shot states are unaffected.

The one command replaces separate manual dependency preparation, direct mock,
relay mock, cached-token parity and receipt-hash commands. It starts a kernel
loopback-only namespace before staging, invokes the existing committed-source
verification, checks the pinned Node runtime and npm manifest/lock, installs a
fresh dependency tree from the existing local npm cache with lifecycle scripts
disabled, and runs the three existing checkers **serially** (no concurrent
checker load). The spawned environment is cleared aside from minimal PATH, HOME
and locale; npm configuration files are disabled. No external networking or
dependency-cache population is attempted; if the cache is incomplete, stop.

A successful command prints one compact synthetic qualification JSON with the
exact candidate, cell/request counts and original checker stdout SHA-256 values.
The three standalone checkers retain their detailed synthetic reporting if
separate diagnostics are needed. The wrapper fails on any preflight/checker
failure rather than proceeding to a later checker. It uses only fresh owner-only
temporary output, removes it after success or normal failure/interrupt, and never
touches a live state root. An external hard kill may leave that private scratch
directory; only remove the actual wrapper-created scratch if needed.

The wrapper is not a new launch authority. A separately reviewed and explicitly
authorised live campaign still uses its exact existing preflight, exact manifest,
one-shot claim, credential selector and timeout/safety checks. This does not
change RDC approval behaviour, GitHub workflow rules or existing review
requirements. Use the existing trusted commands for live activation and
allowlisted read-only terminal verification; never copy raw responses or
credentials. No merge, deployment or hosted job is implied.
