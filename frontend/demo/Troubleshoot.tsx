import React, { useState } from "react";
import results from "./results.json";

const calls = {
  ram: 'list_running_processes(limit=3, sort_by="memory")',
  cpu: 'list_running_processes(limit=3, sort_by="cpu")',
  inspect: 'get_process_by_name(name="demo-sync")',
  gpu: "get_gpu()",
  kernel: "get_kernel_errors()",
  boot: "get_boot_time_analysis()",
};
const examples = [
  {
    prompt: "Which process is eating my RAM?",
    tools: ["ram"],
    answer: "demo-browser leads at 2,432 MiB of resident memory, over twice the editor’s usage. This single sample cannot establish a memory leak.",
    next: "Check the browser’s task manager for heavy tabs. Compare another reading after saving work and closing unused tabs normally.",
  },
  {
    prompt: "Which process looks suspicious? Is it malware?",
    tools: ["inspect", "cpu"],
    answer: "Low confidence · Needs investigation. demo-sync (fictional PID 81003) leads at 78% CPU with just 192 MiB of RAM. A routine sync could explain this. An unfamiliar name, high RAM or a CPU spike cannot prove malware.",
    next: "Check whether a sync was expected. Verify the executable’s path and package origin with a trusted administrator before taking action. These results cannot verify identity or detect malware. No process is stopped.",
  },
  {
    prompt: "Which graphics driver is my GPU using?",
    tools: ["gpu"],
    answer: "The sample Radeon RX 6600 uses the amdgpu kernel driver and reports 8 GiB of video memory. This checks graphics hardware only. It cannot tell whether every device driver is current.",
    next: "Compare the card and driver with your distribution’s hardware documentation. If the screen flickers, try the kernel warning example.",
  },
  {
    prompt: "Did the kernel log a graphics driver warning?",
    tools: ["kernel"],
    answer: "There is one amdgpu display error. A screen update timed out 42 seconds after boot. This could line up with a freeze, but one event cannot establish the cause.",
    next: "Compare the timestamp with the freeze. If it repeats, share the redacted error and kernel version with your distribution’s support team.",
  },
  {
    prompt: "What took longest during boot?",
    tools: ["boot"],
    answer: "Startup took 25 seconds. NetworkManager-wait-online.service took 12 seconds, the longest listed service. Services overlap, so those 12 seconds may not all delay login.",
    next: "Compare another boot with the network connected and review which services depend on connectivity before changing startup settings.",
  },
] as const;

export function Troubleshoot() {
  const [index, select] = useState(0);
  const item = examples[index];
  return <section className="trouble" aria-label="Troubleshooting examples">
    <h2>Ask SysPilot</h2>
    <p>Choose a question. These are scripted examples with real diagnostic output from fictional Linux data. No live AI or device access.</p>
    <div className="conversation">
      <div className="questions" role="group" aria-label="Choose a prompt">
        {examples.map(({prompt}, i) => <button key={prompt} aria-pressed={index===i}
          aria-controls="response" onClick={()=>{select(i); if (window.matchMedia("(max-width:720px)").matches) document.getElementById("response")?.scrollIntoView();}}>{prompt}</button>)}
      </div>
      <article id="response" aria-live="polite" aria-atomic="true">
        <div className="bubble">{item.prompt}</div>
        <h3>Scripted interpretation</h3>
        <p>{item.answer}</p>
        {index===0 && <ol>{results.ram.processes.map(p=>
          <li key={p.pid}><span>{p.name}</span><strong>{p.memory_mb.toLocaleString("en-US")} MiB</strong></li>)}</ol>}
        <h3>Suggested next step</h3><p>{item.next}</p>
        <h3>SysPilot tool output · Synthetic fixtures</h3>
        {item.tools.map(id=><div key={id} className="evidence">
          <code>{calls[id]}</code>
          <pre>{JSON.stringify(results[id], null, 2)}</pre>
        </div>)}
      </article>
    </div>
    <p className="scope">These diagnostics belong to the full local development app. The terminal examples above show the narrower alpha.3 results. Hosted AI chat requires a configured provider, model and key. Fees may apply.</p>
  </section>;
}
