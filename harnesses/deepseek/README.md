# DeepSeek Harness

First qualification target. Upstream: https://github.com/deepseek-ai/deepseek-harness

Record an exact upstream package version and runtime requirements, verify headless installation without credentials, then qualify one authorised provider and native session continuation separately. Do not treat the synthetic checkpoint CI as a DeepSeek test.

## Offline qualification (#1)

Evidence: [initial run](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/47493921590), [diagnostic run](https://github.com/8ft0-ai/agent-harness-lab/actions/runs/47494531543) at commit `72ee1636ec8fd653935ac3b968ebc9fed0375fba`. The latter completed successfully.

| Item | Observed |
|---|---|
| Package | `@deepseek-ai/dsh@0.2.2-rc.5`, MIT, Node >=24.9.0 |
| Registry integrity | `sha512-cNbp12tLYLUTXaVli7zwwMjzmmEVCD1PRldg4oKtXM4+lFYckcaliMS2PU/FoThB4iAN/fKOSID0nrtRZU4Gjw==` |
| Container | `node@sha256:9a870218441ce75f25e49dff2ab2a8eefd47004b77da810b4b51986adf4cffcc` |
| Runtime | Node 24.23.0, npm 11.21.3, Linux x64 |
| Native loader, entry and platform package | 0.1.10, N-API v9 |
| Dependency lock SHA-256 (both runs) | `16ed05c5c0186d087e5ef338b7238714167686fd911e7de80a85cbb8e6116022` |
| Runner | Ubuntu 26.04, 4 vCPU, ~15.6 GiB RAM, 86 GiB available disk |

The executable procedure is [the qualification workflow](../../.github/workflows/deepseek-headless.yml). Install the exact package in a disposable container with strict engines. The workflow checks the generated lock digest against the observed dependency graph; a changed graph fails rather than silently qualifying different dependencies. The full lockfile is not yet archived, so this detects drift but does not guarantee reconstructability.

Run the installed CLI as non-root with no network, no inherited credentials, a read-only package mount/root, dropped capabilities and ephemeral home/fixture directories. Set `NARB_DISABLE_NATIVE_CACHE=1`. Keep /tmp noexec: the native loader otherwise copies its prebuilt shared object into /tmp and fails to map the executable segment. The diagnostic run reproduced cached loading exit 1 and uncached loading exit 0 under the same conditions. No upstream patch or weaker mount is needed.

The CLI reports its exact version, generates a nonempty configuration, displays headless help, and starts a synthetic task. The accepted negative result is exit 1 with the explicit MISSING_CREDENTIAL diagnostic for the default provider. A successful answer is not expected with no configured provider. This qualifies stock headless startup and the missing-credential boundary, not successful reasoning, tools, model compatibility, or session recovery.

No provider requests or credential configuration are part of this test. Provider qualification (#2) requires separate bounded synthetic execution with explicit authorisation; native continuation is separate again.
