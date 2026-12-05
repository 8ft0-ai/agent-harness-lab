# Security and public-data boundary

This is a public research repository. All committed content, Actions logs and artefacts must be suitable for public disclosure.

Do not commit credentials, private repository data, real operational memory, session histories containing sensitive data, or unredacted provider responses. Do not archive an entire home directory. Persist only allowlisted, synthetic or explicitly public data. Real operational state belongs in access-controlled storage outside this repository.

Default CI uses no secrets and no live inference. Credential-bearing experiments must be explicitly triggered by trusted maintainers with narrowly scoped credentials, pinned dependencies and bounded resource use. Untrusted pull requests must never receive secrets or elevated permissions.

Agent-authored plugins run with the permissions of their host: qualify changes in isolation and retain a known-good configuration. Do not expose arbitrary plugin installation to public inputs.

Report vulnerabilities privately through GitHub private vulnerability reporting if enabled; otherwise avoid publishing exploit details or sensitive data in an issue.
