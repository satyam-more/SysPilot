# Alpha.8 local diagnostic preview QA

Independent exact-source review passed 2,525 guarded fixture-only tests and 586 targeted checks.

| Measured component | Executable lines | Conditional outcomes |
| --- | ---: | ---: |
| Local CLI | 100% | 96% |
| Diagnostic registry | 98.47% | 90% |
| Fixed utility reader | 100% | 81.58% |
| System planner | 100% | 94.83% |
| Chat registry | 100% | 91.67% |
| Local report renderer | 100% | 92.86% |
| Changed legacy collectors | 100% | 85.48% |

With Python 3.12 and development test dependencies, run `HOME="$(mktemp -d)" XDG_CONFIG_HOME="$(mktemp -d)" python scripts/check_local_diagnostics_coverage.py`.

The extracted reproducible alpha.8 archive passed SHA-256 verification against the 25 exact tracked files with safe relative regular-file members. Archive SHA-256: `08731aca908a4048fa47d1888b1962e11a94ec29b557d7188a4e6fbe9039eb67`. An independent isolated Python -I -S -B exercise listed all 100 diagnostic names without importing psutil, ran 100 synthetic renderer reports, rejected arbitrary paths and action names, and used simulated process and connectivity collectors to check opt-in process names and inaccessible kernel results. No live system reads, provider calls, real user data or external dependency installation were used. This is a read-only CLI prerelease, not the GUI, AI assistant, or hosted backend. Device and distribution compatibility remain unverified.
