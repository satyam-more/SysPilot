# Stop a managed load sampler

From a trusted foreground Linux terminal in the extracted alpha.10 directory
or repository root, use an ordinary account and a trusted Python 3.12 interpreter.

```sh
python3.12 -ISB scripts/managed_sampler.py --sample-load
```

This starts exactly one child. It samples the one-minute system load average
roughly once per second for 20 readings. The initial value appears immediately.
The final summary shows the sample count, minimum, maximum and last value.
Linux load includes runnable and uninterruptible tasks, may reflect the wider
host and changes slowly. It cannot identify CPU percentage or a specific culprit.

Review the displayed child PID and consequence. To finish early, type the exact
STOP phrase within 15 seconds. Any remaining samples are skipped. Enter
`deny` or `cancel` to decline early stopping and keep the full run. An invalid,
replayed or expired answer also leaves the job to complete. There is no second
attempt. Ctrl+C interrupts the terminal job itself and may prevent a result.

## Result and privacy

The terminal displays the transient PID, challenge and aggregate measurements.
Keep it private. Status events on stderr contain only fixed labels. No files,
history database, listeners or model requests are used by the sampler.

- Exit 0 and `stopped` mean the worker acknowledged the private stop byte with
  its dedicated exit code. A `requested` event alone cannot confirm an exit.
- Exit 0 and `completed` mean all 20 readings were received after a normal exit.
- Exit 1 with `unverified` means the run or cleanup could not be confirmed.
  Exit 2 means invalid invocation. Terminal failure can prevent status output.

## Eligibility and failure model

Only the current single-threaded supervisor's own fixed fork is eligible. No
executable, PID, path or approval can be supplied on the command line. Root,
mixed credentials, detached terminals, noncanonical input and unsupported
pidfd environments are refused. The supervisor retains a pidfd, checks live
child status using waitid, rejects self, parent and session or group leaders,
and compares process group, session, terminal, child and descriptor identity
before requesting a stop. Approval is one foreground read against a fresh
challenge bound to the current stack frame. The only stop operation writes
one byte to a private pipe. There is no signal or numeric PID fallback.

The worker exits on control EOF or its own sample limit. The parent allows
two seconds for startup and an approved exit, up to 22 seconds for normal
completion after review, and a further two seconds for exceptional cleanup.
No force kill occurs. Kernel stalls, suspension and terminal I/O can extend
wall time. A failed supervisor can leave a child briefly alive. A broken pipe
or a normal exit racing an approved request cannot establish a successful stop.

Trust the kernel, interpreter, checkout and local account. Foreground input
does not prove human presence against terminal automation or compromised
same-user code. Existing targets remain [preview-only](process-preview.md).
Even a matching name, UID and start tick cannot prove management consent,
exclude a critical service or ancestor, or rule out program replacement and
unsaved work. No external process, desktop session or service is eligible.
