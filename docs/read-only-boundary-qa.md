# Read-only boundary verification

Independent exact-source review passed 2,318 guarded fixture-only tests and 72 targeted tests, including nine independent security regressions.

| Component | Executable lines | Conditional outcomes |
| --- | ---: | ---: |
| Loopback guard | 100% | 96.88% |
| System route | 100% | 100% |
| Legacy action compatibility code | 98.67% | 93.48% |
| Retired MCP server and launcher | 100% | 100% (no conditional sites) |
| Scoped browser-auth functions | 95% | 90% |
| Disabled recursive scan | 100% | 100% (no conditional sites) |

Run with Python 3.12 and test dependencies using disposable HOME and XDG_CONFIG_HOME: `HOME="$(mktemp -d)" XDG_CONFIG_HOME="$(mktemp -d)" python scripts/check_readonly_boundary_coverage.py`.

All command execution, file writes, recursive scanning and broad HTTP MCP routes are disabled in the development profile. Cancellation reports permanent revocation; legacy confirmations cannot execute. The app requires an actual loopback peer and exact allowed Host/Origin, rejects forwarding headers, and documents disabling proxy rewriting. Use only locally; a tunnel or local proxy could conceal origin. The two-tool stdio snapshot remains supported. These mock and in-process ASGI tests do not establish browser, Vite, desktop, real hardware or full application release compatibility. The frontend build and browser test run remain unverified.
