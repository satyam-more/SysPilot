# Model provider boundary verification

Independent review of the exact provider-hardening source tree passed 2,265 guarded fixture-only tests, including 12 independently designed regressions. The targeted white-box suite passed 524 checks.

| Component | Executable lines | Conditional outcomes |
| --- | ---: | ---: |
| Hosted API adapter | 100% | 92.50% |
| Local Ollama adapter | 100% | 100% |
| Provider registry | 100% | 89.02% |
| Shared transport | 100% | 89.53% |
| Model settings API routes | 100% | 100% |

Run with Python 3.12 and development test dependencies using disposable HOME and XDG_CONFIG_HOME: `HOME="$(mktemp -d)" XDG_CONFIG_HOME="$(mktemp -d)" python scripts/check_provider_boundary_coverage.py`.

The measurements count executable source lines and conditional bytecode outcomes, not all logical paths or exception edges. Mock transports and synthetic credentials only; the audit hook blocks real sockets and processes. The hosted and loopback adapters use a bounded identity-encoded response, no automatic retry, no redirect or environment proxy, approved endpoints/models, sanitized errors, and a committed provider-selection epoch. A request already dispatched cannot be recalled. The coordination is process-local; settings/keystore persistence is not a distributed transaction. Live provider compatibility, frontend compilation, and real device behavior are unverified. This is development code, not a full application release.
