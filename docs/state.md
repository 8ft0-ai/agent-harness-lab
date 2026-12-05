# State and recovery contract (initial)

Compute is disposable. Source and configuration live in Git; task intent and acceptance evidence live in Issues; public synthetic checkpoints may use Actions artefacts for bounded tests. Artefacts expire and are not an authoritative long-term database.

A native session checkpoint must identify the harness and exact version, session ID, workspace revision, schema version and allowlisted files with integrity hashes. It must exclude secrets, unrelated home files and private content. Do not restore untrusted archives or allow paths outside the designated directory.

Initial synthetic test creates a deterministic JSON checkpoint on runner A and restores and verifies it on runner B in the same workflow. The two jobs have separate workspaces. A later qualification must demonstrate actual native harness continuation, including across separate workflow runs, interruption semantics and external side-effect reconciliation. No claim of native session recovery is made by this scaffold.

Operational state should be stored outside this public repository in private durable object storage. Introduce concurrency control for each logical session when implementing real recovery.
