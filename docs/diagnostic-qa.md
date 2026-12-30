# Independent diagnostic quality gate

Run `python scripts/check_diagnostic_coverage.py` from a Python 3.12 development environment with the repository's test dependencies. This runs the four read-only diagnostic modules and independent network/storage cases with guarded external operations and mocked collectors. It fails below 80% measured executable-line or conditional-bytecode branch-outcome coverage for any diagnostic module. The branch metric counts both outcomes of conditional jumps and `FOR_ITER` instructions using Python's `sys.monitoring`; it is not a coverage.py report and does not guarantee every exception path or runtime behavior was exercised.

| Module | Executable lines | Conditional branch outcomes |
|---|---:|---:|
| Performance | 86/89 (96.63%) | 47/58 (81.03%) |
| Hardware | 108/112 (96.43%) | 68/80 (85.00%) |
| Network | 133/133 (100.00%) | 92/100 (92.00%) |
| Storage | 108/108 (100.00%) | 69/72 (95.83%) |

296 targeted mocked tests passed, including 57 independent network and 62 independent storage QA cases; 425 mocked full-suite tests passed. Source review and output-redaction checks were performed. These measurements apply to the four new diagnostic modules at PR #12's reviewed head `cee1b985acb386c9a294507796f85204250a6d16`, not the entire repository. Real hardware, live network/provider calls, standalone MCP transport and production integration remain unverified.
