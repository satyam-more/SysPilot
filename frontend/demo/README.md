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
