# Privacy pause verification

Independent exact-source testing passed 2,345 guarded fixture-only tests, with 48 targeted tests including four independent regressions. The selected scopes measured 357/357 executable lines and 154/174 conditional bytecode outcomes (88.51%); lowest individual outcome coverage was 80.65%.

Run with Python 3.12 and test dependencies using disposable HOME and XDG_CONFIG_HOME: `HOME="$(mktemp -d)" XDG_CONFIG_HOME="$(mktemp -d)" python scripts/check_privacy_boundary_coverage.py`.

The single-process barrier drains admitted writes before acknowledging pause, persists a regular-file marker, blocks collector startup and history enumeration while paused, and advances the browser timestamp floor at startup/resume. A marker persistence error leaves the running process paused but must be corrected before relying on pause across a restart. Already dispatched provider requests cannot be recalled. No live browser history, actual devices, providers or frontend rendering were accessed or verified. This is development code, not a full application release.
