# Save one local Linux load report

Available in the alpha.10 archive and development checkout.
Choose an existing private working directory you own (mode 0700). In a foreground
terminal there, run the script from a trusted extraction or checkout using its absolute location.

```bash
python3.12 -ISB /path/to/SysPilot-local-0.1.0-alpha.10/scripts/save_report.py --save-load-here
```

The only destination is a fresh syspilot- directory with a random suffix under
the physical working directory, containing load.txt. Review the exact local path,
byte count and ASCII text. Terminal line rendering can differ from the file's LF
endings. Enter the displayed SAVE phrase once within 30 seconds to persist it.
CANCEL, any other response, EOF or a timeout before approval creates nothing.
Do not approve in a recorded, shared or untrusted terminal. The local preview
includes the destination path and one-use challenge. Neither is in the file.

The file contains only three system load averages, the size of this task's
CPU affinity mask and fixed explanatory text. Load can include blocked work and
can reflect a host outside your container. A CPU quota may further restrict
your task. This is a point sample, not an overload verdict. There is no upload,
automatic cleanup, background collector, API, approval cache or persistent log.

## Boundary and failure model

* Trust the local user, terminal, interpreter, checkout, kernel, procfs and
  local filesystem. No protection against a malicious same-UID process, root,
  terminal automation, a compromised mount namespace or changes after final
  validation. Foreground input is separate from models and the browser. It
  cannot prove that a human physically typed the phrase.
* Use an ordinary account without privileges. Root and mismatched real,
  effective or saved IDs are refused. No privilege acquisition. Physical
  directory components use ASCII letters, digits, dot, underscore or hyphen
  (32 components and 512 characters maximum). Ancestors must belong to root
  or the caller and forbid group/other writes. Shared temporary roots fail.
* A single stack frame binds immutable bytes (at most 384), destination,
  foreground identity and boot-time deadline to a fresh challenge. No retry.
  Directory descriptors pin resolved objects. Checks repeat before creation
  and publication. Name replacement by an equally privileged actor cannot
  be ruled out between checks. Use a private directory outside sync folders.
* Linux O_TMPFILE, procfs descriptor linking and directory synchronization
  must work. No fallback. Exclusive mkdir and hard-link creation never replace
  entries. Partial unnamed files are discarded on close. A failure after
  approval can leave an empty 0700 directory or a complete 0600 file. The
  30-second approval window cannot interrupt a stalled kernel operation.
* Terminal status reports saved (exit 0), cancelled or unconfirmed (1), or
  invalid usage (2). After interruption or uncertain completion inspect the
  previewed destination before trying again. The script never deletes an entry
  by name to roll back. A new run selects a new destination.
