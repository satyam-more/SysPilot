# Preview a single process stop

Run from the alpha.10 archive root or development checkout. In a foreground Linux terminal with Python 3.12,
replace 731 with a current PID you selected yourself.

```bash
python3.12 -I -B scripts/process_preview.py --preview-stop 731
```

Check the PID and start tick against your intended process. The preview explains
what a request to terminate that process could do. It never sends a signal,
creates an approval, or contacts the app, model, MCP server or owned-task lab.
There is no execute option. Ctrl+C cancels inspection. Repeating the command
makes a new observation. An earlier PID may now refer to someone else.

The terminal shows the PID and start tick only as identifiers. The PID may also
appear in shell history or process listings. No names, arguments or environment
are displayed. Standard error reports previewed (exit 0), unavailable (1) or
cancelled (130) when writable. Invalid arguments yield usage (2). There is no
persistent audit log. A write failure may leave partial output.

## Trust and limits

Use an ordinary unprivileged account. Root, mismatched real/effective/saved
credentials, nonforeground terminals and redirected streams are refused.
The script assumes an ordinary Linux procfs matching the caller's PID namespace.
It reads bounded status and stat samples for that one PID twice while holding
a pidfd. It checks four target UIDs, start tick, process group, session and
pidfd exit readiness, and rejects snapshots aged five seconds or more at the
final check. Kernel calls themselves have no hard deadline. Missing pidfd
support, restricted procfs or incomplete samples can prevent a preview.

PID 1, self, direct parent, group leaders and session leaders are excluded.
These filters cannot identify every ancestor, critical service or desktop
component. A process can change programs without changing start time, change
after sampling, or have been replaced before selection. Matching ownership
does not establish safety. Execution remains blocked pending a separately
reviewed protected-target policy, durable identity across selection and use,
independent expiring one-use human approval, revocation and outcome handling.
