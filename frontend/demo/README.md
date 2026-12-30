# Static Linux snapshot demo

Based on the trends UI at e6cf06aadf928a5dc82c2f665acca7d4ddaf183e. The sample sequence is fictional. Only explicit GitHub links leave the page. No backend, API key or environment configuration is needed.

From the repository root using Node 24 and npm, run:

```sh
cd frontend
npm ci --ignore-scripts --no-audit --no-fund
./node_modules/.bin/vite build demo
```

Package only the contents of `frontend/demo/dist/` with index.html, _headers and assets at the root. Do not upload the repository or the development application. The supplied headers apply on Cloudflare Pages. Verify headers and the visible demo warning again after publishing.
