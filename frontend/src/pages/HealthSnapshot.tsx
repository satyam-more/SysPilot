import { useRef, useState } from "react";
import { guidance, makeReport, usageRange } from "./healthReadings";
import { useHealthReadings } from "./useHealthReadings";

export function Pulse() {
  return (
    <svg aria-hidden="true" viewBox="0 0 32 32" width="32" height="32" fill="none">
      <rect width="32" height="32" rx="9" fill="#52e0bd" />
      <path d="M5 17h6l3-9 5 16 3-9 2 2h3" stroke="#092019" strokeWidth="2.4"
        strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Meter({ label, values, detail }: { label: string; values: number[]; detail: string }) {
  const percent = values[values.length - 1];
  return (
    <div className="usage-meter">
      <h3>{label}</h3>
      <strong>{percent}<small>%</small></strong>
      <div aria-hidden="true"><span style={{ width: percent + "%" }} /></div>
      <span>{detail}</span>
      {values.length > 1 && (
        <>
          <svg aria-hidden="true" className="usage-trend" viewBox="0 0 160 40" preserveAspectRatio="none">
            <path d="M0 20H160" stroke="currentColor" strokeDasharray="3 4" opacity=".25" />
            <polyline fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
              points={values.map((v, i) => `${i * 160 / (values.length - 1)},${38 - v * 0.36}`).join(" ")} />
          </svg>
          <span>{usageRange(values)}</span>
        </>
      )}
    </div>
  );
}

function Report({ text }: { text: string }) {
  const [message, setMessage] = useState("");
  const preview = useRef<HTMLTextAreaElement>(null);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setMessage("Copied to clipboard.");
    } catch {
      preview.current?.focus();
      preview.current?.select();
      setMessage("Copy the selected text manually or save the file.");
    }
  }

  return (
    <details className="snapshot-report" onToggle={() => setMessage("")}>
      <summary>Preview report</summary>
      <p>Only the usage percentages below are included. Nothing is sent automatically.</p>
      <textarea readOnly ref={preview} aria-label="Health report" value={text} rows={text.split("\n").length} />
      <div className="snapshot-actions">
        <button type="button" onClick={copy}>Copy report</button>
        <a download="syspilot-health.txt" href={"data:text/plain;charset=utf-8," + encodeURIComponent(text)}>
          Save as text
        </a>
        <span role="status">{message}</span>
      </div>
    </details>
  );
}

export default function HealthSnapshot() {
  const { history, busy, failed, watching, notice, clear, refresh, startWatch, stopWatch } = useHealthReadings();
  const h = history[history.length - 1];
  const tips = h ? guidance(history) : [];
  return (
    <section className="snapshot" aria-label="Local health snapshot">
      <div className="snapshot-head">
        <div>
          <h2>System snapshot</h2>
          <p>Read-only · No AI key needed</p>
        </div>
        <div className="snapshot-actions">
          {watching ? (
            <button type="button" onClick={stopWatch}>Stop watch</button>
          ) : (
            <>
              {h && <button className="watch-button" type="button" onClick={startWatch} disabled={busy}>
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor"
                  strokeWidth="1.5" aria-hidden="true">
                  <circle cx="8" cy="8" r="6.5" /><path d="M8 4v4l3 1.5" />
                </svg>
                Watch 1 min
              </button>}
              <button type="button" onClick={refresh} disabled={busy}>
                {busy ? "Checking…" : failed ? "Try again" : h ? "Refresh" : "Check this computer"}
              </button>
            </>
          )}
        </div>
      </div>
      <div role="status" className="watch-status">
        {watching ? "Watching every 5 seconds. Hiding this window stops the watch." : notice}
      </div>
      {failed && <p role="alert">Couldn’t read system health. Check the local server and try again.</p>}
      {h && (
        <>
          <div className="usage-grid" aria-busy={busy}>
            <Meter label="CPU" values={history.map((r) => r.cpu)}
              detail={h.cores ? h.cores + " logical CPUs" : "Processor usage"} />
            <Meter label="Memory" values={history.map((r) => r.memory)}
              detail={h.availableGiB.toFixed(1) + " GiB available"} />
            <Meter label="Root disk" values={history.map((r) => r.disk)}
              detail={h.freeGiB + " GiB free"} />
          </div>
          <div className="snapshot-note">
            <span aria-live={watching ? "off" : "polite"}>{failed ? "Last successful check" : "Checked"} at {h.time}</span>
            {history.length > 1 && <span>Last {history.length} readings · Oldest first</span>}
            <span>Uptime · {h.uptimeHours < 0.1 ? "under 6 min" : h.uptimeHours + " h"}</span>
          </div>
          {tips.length > 0 && (
            <ul className="snapshot-tips" aria-label="Local suggestions">
              {tips.map((tip) => <li key={tip}>{tip}</li>)}
            </ul>
          )}
          {!watching && !busy && (
            <div className="snapshot-foot">
              <Report text={makeReport(history)} />
              <button className="clear-readings" type="button" onClick={clear}>Clear readings</button>
            </div>
          )}
        </>
      )}
    </section>
  );
}
