# Linux preview verification

- [Alpha.1](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.1) published at `26494dd`. Download digest, installation, stdio ping and four aggregate readings verified.
- [Alpha.2](https://github.com/satyam-more/SysPilot/releases/tag/v0.1.0-alpha.2) published at `72a3260`. Download digest, installation, terminal summary, JSON and stdio profile verified.
- Alpha.3 candidate adds four local-only checks. No new MCP capabilities. The minimal archive is the intended distribution. Full repository services remain outside the release.

Run the focused suite from the source checkout with snapshot dependencies, pytest and pytest-asyncio installed:

```sh
python -m pytest tests/unit/test_diagnostic_cli.py tests/unit/test_snapshot_cli.py tests/integration/test_snapshot_mcp.py
```

Before publishing, verify the archive manifest, digest, clean install and synthetic CLI responses. Test the published download again after release. For rollback, disconnect the client and reinstall a verified earlier release in a new directory. Never move an existing tag.
