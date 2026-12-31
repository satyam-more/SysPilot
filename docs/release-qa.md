# Linux preview verification

The public alpha.7 cumulative prerelease consolidates the historical, individually verified alpha.7–17 candidates below. Those candidate numbers are internal staging labels, not separate published releases. The public alpha.6 is the preceding release. All reviewed source commits and candidate branches remain available; this package changes documentation/version labels only from the reviewed alpha.17 candidate.

- [Alpha.1](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.1) published at `26494dd`. Download digest, installation, stdio ping and four aggregate readings verified.
- [Alpha.2](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.2) published at `72a3260`. Download digest, installation, terminal summary, JSON and stdio profile verified.
- [Alpha.3](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.3) published at `3d3aaff`. Download digest, clean installation and eight mocked CLI checks verified.
- [Alpha.4](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.4) published at `b417660`, verified download and eight mock CLI checks; limits utility capture during reads and skips invalid process rows before ranking. Synthetic tests cover the byte boundary, deadline, error cleanup and mixed process rows. No live utility or standalone MCP validation for this candidate. No new MCP capabilities. The minimal archive is the intended distribution. Full repository services remain outside the release.
- [Alpha.5](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.5) published at `e27a393` with five performance CLI tools from PR #7; download digest and five mock CLI checks verified. Verification: 95 independent fixture checks, 164 mocked development regression tests; no real host, provider, standalone MCP, or full app validation.
- Alpha.6 candidate adds five hardware CLI tools from PR #9. Verification: 90 independent fixture assertions, 205 mocked development regression tests. No live hardware, provider or standalone MCP verification.

Run the focused suite from the source checkout with snapshot dependencies, pytest and pytest-asyncio installed:

```sh
python -m pytest tests/unit/test_diagnostic_cli.py tests/unit/test_snapshot_cli.py tests/integration/test_snapshot_mcp.py
```

Before publishing, verify the archive manifest, digest, clean install and synthetic CLI responses. Test the published download again after release. For rollback, disconnect the client and reinstall a verified earlier release in a new directory. Never move an existing tag.

- Historical alpha.7 staging candidate (not the cumulative public alpha.7) adds five network CLI tools from PR #10. 57 new independent cases, 309 mocked full-development tests; 100% executable-line and 92% measured conditional-bytecode branch coverage for network module. No live hardware/network/provider or standalone MCP validation.

- Alpha.8 candidate adds five storage CLI tools from PR #12. 62 independent cases, 425 mocked regression tests; storage 100% executable lines and 95.83% conditional-bytecode branches. No live disk/hardware/provider or standalone MCP verification.

- Alpha.9 candidate adds defensive policy CLI tools from PR #14. 80 independent cases, 575 mocked regression tests; policy 100% executable lines and 88.89% conditional-bytecode branches. No real system settings were inspected or changed; no provider or standalone MCP validation.

- Alpha.10 candidate completes six batches of five tools with the reliability CLI from PR #16. 64 additional independent cases, 691 mocked regression tests; reliability 100% executable lines and 92% conditional-bytecode branches; all six modules exceed 80%. No live hardware, network, provider, standalone MCP or real system validation.

- Alpha.11 candidate adds five memory accounting tools from PR #19. 70 new independent fixture cases, 796 fixture-only regression tests; 100% executable lines and 94.44% conditional-bytecode branches. No real system readings, live hardware or provider validation.

- Alpha.12 candidate adds five CPU scheduling tools from PR #21. 58 new independent fixture cases, 911 fixture-only regression tests; 100% executable lines and 97.06% conditional-bytecode branches. No live hardware or provider validation.

- Alpha.13 candidate adds five cgroup v2 limits tools from PR #23. 62 new independent fixture cases, 1033 fixture-only regression tests; 100% executable lines and 96.43% conditional-bytecode branches. No live hardware or provider validation.

- Alpha.14 candidate adds five passive network queue tools from PR #25. 60 independent fixture cases, 1156 fixture-only regression tests; 100% executable lines and 95.65% conditional-bytecode branches. No active networking, hardware or provider validation.

- Alpha.15 candidate adds five power policy tools from PR #27. 61 independent fixture cases, 1274 fixture-only regression tests; 100% executable lines and 95.83% conditional-bytecode branches. No live power settings or provider validation.

- Alpha.16 candidate adds five filesystem accounting tools from PR #29. 60 independent fixture cases, 1387 fixture-only regression tests; 100% executable lines and 93.75% conditional-bytecode branches. No user file scans, live hardware or provider validation.

- Alpha.17 candidate adds four kernel recovery indicators from PR #31. 53 independent fixture cases, 1490 fixture-only regression tests; 100% executable lines and 94.12% conditional-bytecode branches. The full development registry contains 100 diagnostics; this minimal archive includes 64 new CLI tools, not the full agent. No failure triggers or live hardware/provider validation.

- Cumulative public alpha.7: source is the verified alpha.17 candidate, with version labels/documentation adjusted; 64 additional standalone CLI tools and unchanged snapshot MCP. 100 diagnostics in the development agent, not in this minimal archive. Re-check exact file hashes, digest and fixture CLI output before publication.
