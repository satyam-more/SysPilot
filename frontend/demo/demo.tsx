import { Terminal } from "./Terminal";
import { Troubleshoot } from "./Troubleshoot";
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { makeReport, usageRange, type Reading } from "../src/pages/healthReadings";
import "../src/pages/health.css";
import "./demo.css";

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

// Fixed, fictional samples. No device APIs or connections are needed.
const cpu = [19, 34, 22, 43, 31, 62, 44, 28, 48, 87, 94, 89, 42, 25, 17, 32];
const memory = [43, 46, 45, 49, 52, 61, 57, 54, 58, 66, 73, 71, 62, 54, 47, 45];
const source = "https://github.com/satyam-more/SysPilot";
function sample(index: number): Reading {
  const i = index % cpu.length;
  const disk = 36 + Math.floor(i / 4);
  return { cpu: cpu[i], memory: memory[i], disk, cores: 8,
    availableGiB: 16 * (1 - memory[i] / 100), freeGiB: 100 - disk,
    uptimeHours: 18, time: "" };
}

function Demo() {
  const [step, setStep] = useState(7);
  const [playing, setPlaying] = useState(false);
  const advance = () => setStep(n => (n + 1) % cpu.length);
  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(advance, 2500);
    const stop = () => { if (document.hidden) setPlaying(false); };
    document.addEventListener("visibilitychange", stop);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", stop);
    };
  }, [playing]);
  const history = Array.from({length: 8}, (_, i) => sample(step + i + 9));
  const h = history[7];
  return <>
    <header>DEMO — simulated Linux readings, no access to your device</header>
    <main>
      <nav><b><Pulse/>SysPilot</b>
        <a href={source} rel="noreferrer" target="_blank">Source ↗</a>
        <a href={source + "/releases/tag/v0.1.0-alpha.3"} rel="noreferrer" target="_blank">Linux CLI ↗</a>
      </nav>
      <Terminal/>
      <Troubleshoot/>
      <h2>Linux health at a glance</h2>
      <p>Play a sample workload to see how CPU, memory and disk usage change over time.</p>
      <section className="snapshot" aria-label="Simulated Linux snapshot">
        <div className="snapshot-head">
          <div><h2>System snapshot</h2><p role="status">{playing ? "Playing" : "Paused"} · Sample {step+1} of 16</p></div>
          <div className="snapshot-actions">
            <button onClick={()=>setPlaying(!playing)}>{playing ? "Pause" : "Play demo"}</button>
            <button className="secondary" onClick={()=>{setPlaying(false); advance();}}>Next sample</button>
          </div>
        </div>
        <div className="usage-grid">
          <Meter label="CPU" values={history.map(r=>r.cpu)} detail="8 logical CPUs"/>
          <Meter label="Memory" values={history.map(r=>r.memory)} detail={h.availableGiB.toFixed(1)+" GiB available"}/>
          <Meter label="Root disk" values={history.map(r=>r.disk)} detail={h.freeGiB+" GiB free"}/>
        </div>
        <div className="snapshot-note"><span>8 samples · Oldest first</span><span>Uptime · 18 h</span></div>
        <aside>{h.cpu >= 85 ? "CPU spike in this sample. Compare the steep CPU rise with the smaller change in memory." :
          "CPU usage is below 85% in this sample. Watch samples 10–12 for a spike."}</aside>
        <details onToggle={e=>{if(e.currentTarget.open)setPlaying(false);}}>
          <summary>Preview report</summary>
          <pre>{makeReport(history).replace("Local health summary","Simulated Linux readings")}</pre>
        </details>
      </section>
      <footer>Simulated data only. No device scans, chat, sign-in or system actions. The two links above open GitHub.</footer>
    </main>
  </>;
}
createRoot(document.getElementById("root")!).render(<Demo/>);
