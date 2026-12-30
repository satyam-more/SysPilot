# Contributing to SysPilot

A good first contribution can be a reproducible Linux setup fix, a test for a missing sensor, or an accessibility improvement. Start with the [roadmap](README.md#help-shape-the-first-release) and [open issues](https://github.com/satyam-more/SysPilot/issues). For larger changes, describe the user problem and the smallest example that demonstrates it before writing code.

Use [private reporting](SECURITY.md) for security problems. Remove names, tokens, paths, browser history and command output that could identify a person or machine.

## Run the checks

Fork and clone the repo, create a branch and follow the [browser setup](README.md#run-locally). Run commands from the project root in the activated virtual environment. The tests use fixtures for provider responses. Leave API keys out of your test environment.

```bash
python -m pip install -r requirements-web.txt -r requirements-dev.txt
python -m pip check
python -m pytest -q
npm ci --prefix frontend
npm run build --prefix frontend
python scripts/check_mcp.py --snapshot
```

For changes to user sessions, approvals or collectors, work in a disposable Linux account or isolated environment with an empty keyring and no personal history. Do not run the app as root. Use fake readings for automated assertions and mock any system-changing action.

### Browser and full MCP checks

Start the built app on loopback as described in the README. With that server running, open a second terminal at the repository root. Set `CHROMIUM_PATH` to your installed Chromium executable.

```bash
.venv/bin/python scripts/check_mcp.py
CHROMIUM_PATH=/usr/bin/chromium npm run check:browser --prefix frontend
```

The [browser checks](frontend/tests/browser.mjs) use a fresh context per case, read local metrics and intercept chat requests. They cover refresh failure and retry, a narrow window with storage disabled, suggested questions, and history limits. Rebuild the frontend and restart the server after changing the production bundle.

### Where to add tests

- Put deterministic Python checks in `tests/unit/` and tests that cross API or MCP boundaries in `tests/integration/`.
- Keep the stdio snapshot tool list explicit. Test that it returns only aggregate metrics.
- Check keyboard focus and narrow layouts when changing the interface. Use a fresh profile with no key for screenshots. Verify that the capture contains no identifying information.

## Send a change

1. Keep each pull request focused on one user-visible outcome. Explain how to reproduce the problem and how your change addresses it.
2. Add a regression test for fixes. Include the checks you actually ran, any skipped checks and the Linux environment you used.
3. Update setup instructions when a command, dependency, endpoint or permission changes. Keep local configuration, generated builds and secrets out of Git.
4. Call out any new data collection, network request or system action so reviewers can evaluate it.

Contributions are distributed under the project's [MIT license](LICENSE).
