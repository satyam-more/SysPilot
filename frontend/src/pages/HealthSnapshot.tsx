import { useEffect, useRef, useState } from "react";
import { mountChecks } from "./localChecks";
import { sysAPI, type SystemHealth } from "../api/client";

export function Pulse() {
  return (
    <svg aria-hidden="true" viewBox="0 0 32 32" width="32" height="32" fill="none">
      <rect width="32" height="32" rx="9" fill="#52e0bd" />
      <path d="M5 17h6l3-9 5 16 3-9 2 2h3" stroke="#092019" strokeWidth="2.4"
        strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Meter({ label, percent, detail }: { label: string; percent: number; detail: string }) {
  return (
    <div className="usage-meter">
      <h3>{label}</h3>
      <strong>{percent}<small>%</small></strong>
      <div aria-hidden="true"><span style={{ width: Math.max(0, Math.min(100, percent)) + "%" }} /></div>
      <span>{detail}</span>
    </div>
  );
}

export default function HealthSnapshot() {
  const [reading, setReading] = useState<{ health: SystemHealth; time: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const checks = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (checks.current) return mountChecks(checks.current, sysAPI.check);
  }, [reading, busy]);

  async function refresh() {
    if (busy) return;
    setBusy(true);
    setFailed(false);
    try {
      const { data } = await sysAPI.health();
      if (![data.cpu?.percent, data.memory?.percent, data.disk?.percent,
        data.memory?.available_mb, data.disk?.free_gb, data.uptime_hours].every(Number.isFinite)) {
        throw new Error("Incomplete health snapshot");
      }
      setReading({ health: data, time: new Date().toLocaleTimeString() });
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  const h = reading?.health;
  return (
    <section className="snapshot" aria-label="Local health snapshot">
      <div className="snapshot-head">
        <div>
          <h2>System snapshot</h2>
          <p>Read-only · No AI key needed</p>
        </div>
        <button type="button" onClick={refresh} disabled={busy}>
          {busy ? "Checking…" : failed ? "Try again" : h ? "Refresh" : "Check this computer"}
        </button>
      </div>
      <div aria-live="polite" aria-busy={busy}>
        {failed && <p role="alert">Couldn’t read system health. Check the local server and try again.</p>}
        {h && (
          <>
            <div className="usage-grid">
              <Meter label="CPU" percent={h.cpu.percent}
                detail={h.cpu.cores ? h.cpu.cores + " logical CPUs" : "Processor usage"} />
              <Meter label="Memory" percent={h.memory.percent}
                detail={(h.memory.available_mb / 1024).toFixed(1) + " GiB available"} />
              <Meter label="Root disk" percent={h.disk.percent}
                detail={h.disk.free_gb + " GiB free"} />
            </div>
            <div className="snapshot-note">
              <span>{failed ? "Last successful check" : "Checked"} at {reading.time}</span>
              <span>Uptime · {h.uptime_hours < 0.1 ? "under 6 min" : h.uptime_hours + " h"}</span>
            </div>
          </>
        )}
      </div>
      {h && !busy && <div ref={checks} />}
    </section>
  );
}
