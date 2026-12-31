# Alpha.9 prepublication checks

The candidate archive `SysPilot-local-0.1.0-alpha.9.tar.gz` is 39,065 bytes.
Its SHA-256 is `d47c0585e9b704b9ef6c01c3dc2b5fc78609be3c68dd6ac241316055dece5a20`.
The corresponding SHA256SUMS digest is `002b6caab6894f1379704a7975ec3bb2af2c48d6311dae44f516f92edcd69bac`.
This note and the repository README are outside the archive.

Independent local review reproduced the archive and manifest byte for byte and
matched all 29 regular files against source. A clean offline Python 3.12
environment on x86-64 Linux installed the pinned psutil 7.2.2 wheel.
The CLI listed the exact 100 names. Guarded checks exercised 100 synthetic
reports, six rejected invocations and three collector calls with stubbed psutil.
These verify dispatch, formatting and selected privacy rules. They do not
validate live readings for every diagnostic.

Disposable foreground tests covered approval, cancellation, stale approval,
collision and directory rename during load export. The selected-process
preview left a live test-owned child running. No arbitrary process termination
was tested or enabled. The scripts assume a trusted terminal and local account.
They cannot defend against another program controlling that account.

This review covers a local candidate. It does not verify GitHub availability,
a post-publication download, other distributions, hardware-specific behavior
or support on every filesystem. Missing evidence is not a health verdict.
