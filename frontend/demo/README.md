# Static Linux snapshot demo

Based on the trends UI at e6cf06aadf928a5dc82c2f665acca7d4ddaf183e. The sample sequence is fictional. Only explicit GitHub links leave the page. No backend, API key or environment configuration is needed.

From the repository root using Node 24 and npm, run:

```sh
cd frontend
npm ci --ignore-scripts --no-audit --no-fund
./node_modules/.bin/vite build demo
```

Package only the contents of `frontend/demo/dist/` with index.html, _headers and assets at the root. Do not upload the repository or the development application. The supplied headers apply on Cloudflare Pages. Verify headers and the visible demo warning again after publishing.

## Troubleshooting examples

The five prompts are fixed. Their interpretations are editorial examples. The evidence is captured from the development diagnostics using mocked process records and command responses. No Python runs in the hosted site.

From the repository root, verify the checked-in results with Python 3.12:

```sh
python3 -m frontend.demo.fixtures | cmp - frontend/demo/results.json
```

## Recorded CLI output

The four transcripts use the published minimal archive at tag v0.1.0-alpha.3, commit 3d3aaff3064604f2425a3a49155d5e435b8f1674. Its SHA-256 is 17ba494cd51e20d5a87e9fce72d731c0eb75fb37da657e75af369b535f8a7a34.

From the extracted release root after installation, set DEMO to the absolute path of this demo directory. Compare the mocked module output with the saved transcripts.

```bash
.venv/bin/python -B "$DEMO/record_cli.py" | cmp - "$DEMO/cli.json"
```

The original five troubleshooting examples below the CLI panel illustrate the wider development application. They use separate fixtures for the full diagnostic functions.
