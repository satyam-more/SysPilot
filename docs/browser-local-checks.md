# Investigate a snapshot locally

In the development browser app, select **Check this computer**. After a successful
snapshot, choose one additional check. Each click requests a fresh reading.
These checks need the existing local browser session and no AI key. They do
not send a chat request. No diagnostic can approve a terminal action.

- **Which processes use RAM?** shows up to five visible processes ranked by
  resident memory. Shared pages may count toward several processes. Select
  the names checkbox and repeat the check to include restricted labels.
  Labels can still be misleading or sensitive. Unchecking clears the result.
  A high reading cannot establish malware or whether an app is safe to close.
- **Which graphics driver?** shows up to eight adapters and recognized kernel
  bindings from the existing PCI check. Unknown labels do not establish a
  missing or obsolete driver.
- **Kernel warnings** counts at most the last 15 nonempty warning/error lines
  returned by the existing kernel reader. No log text is returned. Read access
  can be restricted. A zero count does not certify a healthy machine.

The disclosure below the checks describes [load export](save-report.md),
[process preview](process-preview.md) and the development-only
[managed sampler](managed-sampler.md). They remain separate terminal commands.
The new GET route accepts only ram, ram-names, graphics and warnings. It rejects
query options, requires browser authentication and sets no-store on evidence.
The ten-second browser timeout cancels presentation. A running local collector
may finish later. Keep the browser, local host and terminal trusted.

## Offline verification

From the repository with the existing backend test dependencies, run
`python3.12 -m pytest -o addopts= tests/unit/test_local_checks.py`.
The suite uses the app in memory without its startup collectors, with synthetic
fixtures and no sockets. The frontend unit suite needs Node only.

```sh
cd frontend
node --test tests/localChecks.unit.mjs
```

For end-to-end review, use an isolated checkout with the locked npm packages
cached and CHROMIUM_PATH pointing to a working Chromium executable.

```sh
npm ci --offline --no-audit --no-fund &&
npm run build &&
node tests/localChecks.mjs
```

This last test requires the built React app. It intercepts the document,
assets and API requests in Playwright with a synthetic session and no listener.
It checks 320, 375 and 1280 pixel widths, keyboard activation, name visibility,
failure recovery and the terminal disclosure. The Node unit tests alone do
not verify React mounting, layout or browser accessibility.
