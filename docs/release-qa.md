# Linux snapshot preview checklist

Candidate tested at `3a1ecfc6baac3a0970efb69db81287f84314d384`. Proposed version `v0.1.0-alpha.1`. Publication pending.

## Supported path for this preview

Use the read-only stdio server from the source archive. From its root on Linux with Python 3.12 and venv:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-snapshot.txt
.venv/bin/python scripts/check_mcp.py --snapshot
```

Configure a trusted client to run `.venv/bin/python -m backend.mcp_server.snapshot` in that directory. The server opens no listening port and needs no key. A client may forward readings to a provider. Disconnect the client to stop the process.

The README browser quickstart runs the wider application. It exposes full HTTP MCP tools that can confirm changes without a browser click. Keep that service off for this preview. Desktop, live providers, collectors and command execution are outside the verified scope.

## Repeat before tagging

- [x] Install snapshot dependencies in a fresh environment. Verify ping and exactly two read-only tools. Call get_system_health over stdio and check only CPU, memory, root disk percentages and nonnegative uptime in hours are returned.
- [x] Run the two snapshot integration tests separately and the full Python suite in an isolated home with external connections and subprocesses blocked, command results mocked and collectors disabled. 129 passed including the two snapshot tests. One pytest import warning for anyio.
- [x] Build the frontend with npm and run the four browser tests against a loopback fixture with chat stubbed, HTTP MCP blocked and writes disabled. Four passed. Tested on Debian 13, Python 3.12.16, Node 24.24.0 and Chromium 141.
- [ ] Recheck remote heads and tags, review the final source archive and screenshots for private data, and ensure the release instructions lead with stdio. Retest any changed code.
- [ ] Publish as a prerelease at the reviewed SHA. Verify the public tag, download and repeat the clean install. Record the URL and result.

For rollback, stop the client and remove its server entry. If a release is unsafe, flag it in the release notes and issue a corrected version without moving the existing tag.
