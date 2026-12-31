# Activity lookup safeguards

The browser sends activity questions to `POST /api/ask`. This route checks the browser session and privacy mode before entering the memory loop. The loop selects one configured provider for the request. Hosted providers can receive the question, hints, searches and permitted event fields including titles and excerpts. These may contain private text. Omitting separate path and metadata fields cannot sanitize the text itself.

- Six model turns allow at most five reads. A second premature answer fails. Empty evidence gets a fixed no-match reply. Nonempty evidence does not guarantee an accurate answer.
- Each turn accepts one native function call or standalone JSON (optionally fenced). Only list_events, search_events and get_event are available. A detail lookup requires an ID already returned to this request. Tool results are untrusted. A model can still choose an irrelevant search or repeat misleading text.
- Each result forwards at most 64,000 characters of serialized rows before envelope overhead. The trace records tool names and counts. Failures return generic messages.
- The loop waits up to 120 seconds overall, 60 per generation and five per database read. These are cooperative asyncio deadlines. Cancelling the wait cannot forcibly terminate an already running database thread or retract transmitted data. Privacy checks occur around generation and reads. HTTP exchanges have a separate 30-second generation deadline.
- The built-in adapters return typed failures without retrying or switching providers. The loop permits one extra attempt only for a raw HTTPX connection failure from an alternate adapter. No tool execution is retried.

## Offline checks

Run `python -m pytest -o addopts= -q tests/unit/test_memory_harness.py` in the project test environment. The suite exercises the ASGI route and loop using synthetic events and model responses. For Python 3.12 white-box measurement use the monitoring logic in scripts/check_diagnostic_coverage.py with the target mapping below, the above test file and pytest_asyncio.plugin. Omit the diagnostic CLI runpy block. This measures executable lines and conditional bytecode outcomes.

```python
target = {str(root / "backend/harness" / f"{n}.py"): n for n in ("loop", "registry")}
```

No live provider compatibility or real activity history was tested. System questions use a separate /api/sys/ask path in mcp_server/sysagent.py. Its provider fallback, proposal handling and the full HTTP action-confirmation boundary require separate review. Keep full HTTP actions blocked from release.

## Source and identity checks

An optional context_hint.source restricts the request to filesystem, terminal, shell or browser. The server fills in omitted or null tool sources, rejects conflicting ones before lookup, and checks returned rows. Detail reads require an ID from prior evidence and use its source and permitted status in SQL. Time range and keywords are advisory.

Duplicate IDs in one result fail the request. Across calls the same ID must retain identical projected fields, including during explicit refresh. Retry with a new question if evidence changes. Ollama receives prompt-based tool descriptions and tool-role history. A mock HTTP transport verifies serialization only. Model-specific interpretation remains unverified.

## Independent review

The first review of the memory harness found two failing synthetic adversarial scenarios: a model could broaden an explicit filesystem source filter to terminal, and conflicting duplicate event IDs could overwrite evidence. The corrected commit `167cc819f6d5f48b7aef4b0a7c8ff6c8b8e79442` passed all 25 independent cases, including the two regressions, omitted/wrong source, duplicate and cross-turn evidence, cancellation/timeout, sanitized failure, malformed tool input and an in-memory SQLite permitted-source lookup. In total, 143 targeted and 1,633 full fixture-only regression tests passed (one dependency deprecation warning).

Reproduce the targeted white-box check using Python 3.12:

```sh
python scripts/check_memory_harness_coverage.py
```

Executable-line/conditional-bytecode outcome measurements: loop 196/197 (99.49%) and 140/144 (97.22%); registry 84/84 (100%) and 18/18 (100%); ask route 86/86 (100%) and 17/18 (94.44%). These metrics do not imply semantic answer correctness or successful live provider use. Real activity history and providers were not accessed. A pause cannot retract content already transmitted; a cancelled database thread can finish later.
