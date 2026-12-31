# 100 read-only system diagnostics

Verified the new development registry contains exactly 100 chat-accessible diagnostics: every former 99 remains, and get_cpu_mitigation_status replaces the retired arbitrary recursive file scan. The remaining three informational/disabled action entries are excluded from chat. The new tool reads selected bounded kernel status files, reports aggregate counts locally and never forwards measurements or raw status text to the planner.

Independent exact-source review passed 2,379 guarded fixture-only tests, including three independent regression cases; 468 focused tests passed. The CPU mitigation component reached 100% executable lines and 95.31% conditional outcomes, planner 100% / 94.83%, registry 98.73% / 87.50% and renderer 100% / 92.86%.

Run with Python 3.12 and dev test dependencies using disposable HOME and XDG_CONFIG_HOME: `HOME="$(mktemp -d)" XDG_CONFIG_HOME="$(mktemp -d)" python scripts/check_cpu_mitigation_coverage.py`.

The counts represent ten selected kernel reports, not all CPU flaws, an antivirus scan, a proof of mitigation effectiveness or overall system safety. No live hardware, providers, browser or desktop compatibility tested. Full local app release is still pending compatibility validation.
