# System questions in development

The authenticated browser route `POST /api/sys/ask` uses a model as a diagnostic planner. The browser receives a locally formatted report. Provider prose, reasoning and free-form tool text are omitted. This intentionally limits conversational answers. A tool may return no displayable measurements. A list count describes items returned, which may be a sample.

## Scope

The development chat can select 100 diagnostics. The system-agent registry also contains two disabled proposal placeholders and a guide, all excluded from chat. The recursive large-file scan remains disabled and has no registry entry. HTTP MCP remains disabled. The two-tool stdio snapshot and published CLI archive are unchanged.

Use **Check this computer** without a configured model. Saving credentials activates API mode without a provider request. **Test Connection** explicitly requests the model list. The HTTP deadline is 10 seconds for that check and 30 seconds for generation. A timeout cannot prove the provider did not process or bill the request. Select offline mode to use local Ollama. Selecting a hosted provider requires its configuration and can incur charges. A saved key by itself does not override an offline choice. The existing configuration writer stores the mode in the legacy persistent column. A missing hosted key at startup leaves system questions unconfigured.

The selected model receives the question, up to six recent turns filtered to user messages, tool descriptions or names, its own normalized requests and a flag indicating whether displayable measurements were available. Previous assistant answers and raw measurements are withheld. Earlier user questions can still contain sensitive data. A configuration change stops subsequent turns. It cannot recall a request already sent. Command interpretation uses only the exit code locally.

## CPU mitigation summary

Ask “What CPU mitigations does my kernel report?” in development system chat with a configured model. The planner can request `get_cpu_mitigation_status` with an empty object. No caller-supplied path, arguments, commands or privileges are needed. The question itself goes to your chosen model. The diagnostic response sent back to the planner contains only the availability flag. The trace shows the tool name. Counts and guidance are rendered locally.

The collector checks ten fixed entries under Linux CPU vulnerability sysfs: `spectre_v1`, `spectre_v2`, `meltdown`, `spec_store_bypass`, `l1tf`, `mds`, `tsx_async_abort`, `itlb_multihit`, `retbleed` and `mmio_stale_data`. It rejects symlinks and nonregular entries and reads at most 1,025 bytes per entry including overflow detection. Kernel response time is outside the application's control.

The five counts sum to ten. A mitigation label with a residual vulnerable warning counts as vulnerable. Inconclusive mitigation text, malformed or oversized readings and unfamiliar labels count as unknown. Missing, unreadable or rejected files count as unavailable. If all ten are unavailable, the planner receives a false availability flag. Kernel wording, processor support and virtual machine reporting vary. Review distribution kernel and microcode guidance for vulnerable labels. The sample cannot establish overall security, verify patch currency or detect malware.

## Bounds and limitations

- Up to five model requests of 512 requested output tokens each, four diagnostic reads, one tool per turn. Serialized message and schema budgets are 65,000 characters per turn and 300,000 total. These are separate from provider-specific input token accounting.
- The harness checks decoded responses against a 16,384-character serialized limit. Both adapters first limit streamed response bodies to 256 KiB and reject compression. The local report shows up to 24 rows per read. Paths, raw logs, process IDs and command arguments are withheld.
- Each generation waits up to 30 seconds, each read eight seconds, and the request 90 seconds. These are cooperative deadlines. Already running worker threads can outlast cancellation. Legacy collectors need independent resource review. The model may choose an irrelevant diagnostic. No result establishes malware status.
- Both adapters make one request per exchange. Generation and connection checks ignore proxy environment settings. Ollama may use standalone JSON calls. Native calls must be singular, with a unique ID for hosted responses.
- No live devices, providers or action execution were used to validate this change. Run the synthetic suite with `python -m pytest -o addopts= -q tests/unit/test_system_harness.py`. Use a fixture-only environment for broader integration testing.


## Interpreting local results

Ask “Which process is eating my RAM? Show process names.” to opt in for that question. The report ranks up to eight processes from the first 50 returned samples. It uses resident memory in MiB or sampled CPU percentage. A first CPU reading may be zero. Names are hidden by default. The English request matcher recognizes direct requests for process names or which processes are involved. Only short restricted labels pass, with additional filtering for common secret formats. Labels can still be misleading or personal. Browser chat history may retain the displayed report. High usage alone cannot establish malware.

Ask “Which graphics driver is in use?” to see recognized driver labels for up to eight adapters. An unknown label cannot establish that a driver is missing or outdated. Cgroup limits apply at the visible level and ancestors may impose stricter limits. An unavailable sample never implies a healthy result.

The renderer tests reuse the expected synthetic results of all 64 standalone diagnostics. Run `python -m pytest -o addopts= -q tests/unit/test_system_report.py tests/unit/test_system_harness.py` in the test environment.

## Legacy diagnostic reports

The synthetic planner tests in `tests/unit/test_legacy_report.py` cover all 35 older diagnostics available to chat. Browser history can retain the local reports.

- Bluetooth and Wi-Fi readings show whether any recognized radio is unblocked. They cannot establish pairing or internet access. NetworkManager reports active connections without exposing addresses or names in chat.
- Power readings describe battery draw in watts. Battery health compares full capacity with design capacity. Charge alone cannot establish battery health.
- The report shows up to 16 distinct listening TCP ports from the first 128 records. Local visibility cannot establish remote reachability. Addresses, process IDs and owners are omitted.
- Boot reports parse bounded systemd startup summaries and up to eight activation samples. Add “Show service names” to display short, filtered service labels locally. Complex units, instance names and unsupported timing formats are omitted. Activations can overlap, so a long activation alone cannot establish the cause of a slow boot.
- Local APT listings can be stale. Kernel counts summarize up to 15 nonempty warning or error lines without displaying log text. These checks, radio status and active connections use fixed utility locations, a four-second read budget and a 1 MiB output limit. A failed command or a denied read yields an unavailable result. Other legacy collectors have separate limits.
- Startup entries, peripherals, issue categories and recent package actions are partial observations. Empty samples from these sources cannot distinguish no matches from incomplete access. In that case the report says unavailable. Session and zombie counts omit identities. Mounted filesystems use anonymous numbers. Disk inventory reports sizes only, with SMART health unavailable. Firmware reports only a parsed release year. OS details are limited to recognized architecture and numeric kernel version. Fan, GPU and temperature readings depend on exposed sensors.

These tests exercise synthetic results and mocked command transports. They do not verify utility locations, permissions or formatting on a live Linux installation.

## Independent verification

An independent checkout of the exact tested source tree passed 2,067 guarded fixture-only tests, including 14 independently designed system-harness regression cases. The targeted white-box suite passed 434 tests: system planner 100% executable lines and 94.92% conditional outcomes; legacy renderer 100% and 90.71%; fixed reader 100% and 81.43%; changed legacy collector functions 100% and 93.18%; system report 100% and 92.73%; registry 99.58% and 90.28%. The measured provider-selection/generation and ask-route functions also exceeded 80% on both metrics.

Reproduce the targeted coverage with Python 3.12 and the development test dependencies using an isolated fixture home: `HOME="$(mktemp -d)" XDG_CONFIG_HOME="$(mktemp -d)" python scripts/check_system_harness_coverage.py`. Coverage counts conditional bytecode outcomes, not full path or exception-edge coverage. Real diagnostic reads, subprocess creation and network connections are blocked in this run. No live hardware, provider, frontend build or full HTTP action execution is verified. This is development code, not a full application release.

### Concurrent settings changes

Within one backend process, a settings update invalidates existing selections before touching credentials. Readers may receive an unavailable result during a change. The new selection becomes usable only after the write succeeds. A failed update leaves the process unconfigured. Each successful selection receives a fresh revision, including after reload.

The adapter checks its revision during key lookup, before HTTP dispatch and before accepting the response. A request already dispatched may still be processed or billed. This does not coordinate separate backend processes, roll back keyring changes after a database failure or detect changes made directly in the operating system keyring.
