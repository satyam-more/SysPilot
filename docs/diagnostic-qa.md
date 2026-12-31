# Independent diagnostic quality gate

Run `python scripts/check_diagnostic_coverage.py` from a Python 3.12 development environment with the repository's test dependencies. This runs the thirteen read-only diagnostic modules and independent network, storage, policy, reliability, memory, scheduling, cgroup, queue, power, filesystem accounting and recovery cases with guarded external operations and mocked collectors. It fails below 80% measured executable-line or conditional-bytecode branch-outcome coverage for any diagnostic module. The branch metric counts both outcomes of conditional jumps and `FOR_ITER` instructions using Python's `sys.monitoring`; it is not a coverage.py report and does not guarantee every exception path or runtime behavior was exercised.

| Module | Executable lines | Conditional branch outcomes |
|---|---:|---:|
| Performance | 86/89 (96.63%) | 47/58 (81.03%) |
| Hardware | 108/112 (96.43%) | 68/80 (85.00%) |
| Network | 133/133 (100.00%) | 92/100 (92.00%) |
| Storage | 108/108 (100.00%) | 69/72 (95.83%) |
| Policy | 61/61 (100.00%) | 16/18 (88.89%) |
| Reliability | 92/92 (100.00%) | 46/50 (92.00%) |
| Memory accounting | 82/82 (100.00%) | 34/36 (94.44%) |
| CPU scheduling | 99/99 (100.00%) | 66/68 (97.06%) |
| Cgroup v2 limits | 94/94 (100.00%) | 54/56 (96.43%) |
| Passive network queues | 89/89 (100.00%) | 44/46 (95.65%) |
| Power policies | 81/81 (100.00%) | 46/48 (95.83%) |
| Filesystem accounting | 75/75 (100.00%) | 30/32 (93.75%) |
| Kernel recovery indicators | 71/71 (100.00%) | 32/34 (94.12%) |

562 targeted mocked tests passed, including 57 independent network, 62 independent storage, 80 independent policy, and 64 independent reliability QA cases; 691 mocked full-suite tests passed. Earlier batches also passed 95 independent performance and 90 independent hardware assertions. Source review and output-redaction checks were performed. These measurements apply to the six new diagnostic modules at PR #16's reviewed head `87de887ca479e42db9a2debad5fd829f479c4b2d`, not the entire repository. Real hardware, live network/provider calls, standalone MCP transport and production integration remain unverified.

## Batch 7 QA

At reviewed head `44a48e073c59256c685e1fc0a14426c57dd7cc32`, independent memory fixture testing added 70 cases across all five new diagnostics, including fixed-source/read size and flags, exact fields, uint64 boundaries, malformed tokens, denied and interrupted reads, incomplete data and refusal of input overrides. The guarded checker passed 667 targeted cases; the full fixture-only regression passed 796 tests with one dependency deprecation warning. Legacy host and command-dependent tests were isolated with synthetic fixtures rather than executing real probes. Coverage applies to these seven modules only. No live hardware or provider validation.

## Batch 8 QA

At reviewed head `447095e48c0a9d9a4abe5b01bf2669482e06d5e2`, 58 independent fixture cases exercised all five scheduling tools, including fixed reads, byte limits and flags, exact aggregation at uint64 boundaries, version and malformed rows, permission and timeout failures, argument rejection, and real-time budget limits. 782 targeted guarded tests and 911 full fixture-only regression tests passed (one dependency deprecation warning). Coverage applies to eight modules only; no live hardware or provider validation.

## Batch 9 QA

At reviewed head `0362bf4cd9ff8024cba6f9918f733b069190cb41`, 62 independent fixture cases covered five visible-root cgroup limit checks. Checked exact reads/byte bounds/flags and fields, permission/timeout failure, no input override, numeric bounds, nonoverlapping CPU ranges and aggregated I/O limits. 904 targeted guarded tests and 1033 fixture-only regression tests passed (one dependency warning). All nine modules exceed 80% for both measures. No live cgroup, hardware, provider, or full app validation.

## Batch 10 QA

At reviewed head `6706bf98c1cbabeaaebae3aefd55bdc91ed1d4b4`, 60 independent fixture cases covered each of five passive networking queue/error counters, including output privacy, exact fixed paths/read bounds/flags, numeric and hex boundaries, duplicate and incomplete rows, rejected input overrides and permission/timeout failures. 1027 targeted guarded tests and 1156 fixture-only regression tests passed (one dependency warning); all ten modules exceed 80% for both measures. No active probes, live networking, hardware, provider or full app validation.

## Batch 11 QA

At reviewed head `87996831e7cdbe36b13c9a51d524ef53ef15f1de`, 61 independent fixture cases checked all five power policy indicators, including exact fixed reads/flags/byte bounds, allowlisted modes, signed integer boundaries, privacy and malformed/duplicate selections, permission/timeout failures and rejected inputs. 1145 targeted guarded tests and 1274 full fixture-only regression tests passed (one dependency warning); all eleven modules exceed 80% for both measures. No live hardware or settings inspected or modified, provider or full app validation.

## Batch 12 QA

At reviewed head `63418fe932e5ed89e7a3c4cce80682c1e89017a0`, 60 independent fixture cases checked five filesystem accounting tools, including fixed paths, byte bounds/flags and output fields, uint64 limits, invalid/missing or duplicate fields, permission and timeout failure, privacy and input rejection. 1258 targeted guarded tests and 1387 full fixture-only regression tests passed (one dependency warning). All twelve modules exceed 80% for both metrics. No user file scanning, live hardware, provider or full app validation.

## Batch 13 and 100-diagnostic milestone

At reviewed head `83ae4ef09d0bf63ef78295a7f5e0b454d7aae205`, 53 independent fixture cases (including a registry assertion) checked four recovery indicators: hung-task timeout, watchdog configuration, panic restart policy, and crash-kernel loaded status. 1361 targeted guarded tests and 1490 full fixture-only regression tests passed, with one dependency deprecation warning. Recovery coverage reached 71/71 executable lines and 32/34 conditional bytecode outcomes (94.12%). All thirteen modules exceed 80% for both metrics; this is not a coverage claim for the entire application. Static registry inspection confirmed 39 original entries, 64 distinct new read-only names across 13 modules without collisions, and 103 total entries. Excluding exactly propose_file_write, propose_action, and generate_fix_guide yields 100 diagnostics in the full development system agent; the 64 new checks have standalone CLI entry points. The separate snapshot MCP remains two tools, full HTTP MCP unchanged and its action approval gate remains a release blocker. The public alpha.5 archive excludes the full agent and most subsequent tools. No live host settings, crash images, failure triggers, hardware or model/provider behavior were tested.
