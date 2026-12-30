import React, { useState } from "react";
import captures from "./cli.json";

const checks = [
  ["RAM", "The browser leads in resident memory. Names are optional and may reveal private information."],
  ["CPU", "The sync process leads in CPU usage. High usage alone cannot identify malware."],
  ["GPU", "The sample graphics card uses amdgpu. This checks the active driver, not whether an update is available."],
  ["Kernel", "One warning or error line appears in the sample. The CLI counts up to 15 nonempty lines and omits log text."],
];

export function Terminal() {
  const [selected, setSelected] = useState(0);
  const { command, output } = captures[selected];
  return <section className="terminal" aria-labelledby="terminal-title">
    <h1 id="terminal-title">Linux CLI results <span>v0.1.0-alpha.3</span></h1>
    <p>Recorded synthetic test results from the published CLI. Choose a check to see its command and output. Nothing runs on your device.</p>
    <div className="switcher" role="group" aria-label="Recorded diagnostic">
      {checks.map(([label], i) => <button key={label} aria-pressed={selected === i}
        aria-controls="transcript" onClick={() => setSelected(i)}>{label}</button>)}
    </div>
    <div id="transcript" aria-live="polite" aria-atomic="true">
      <code>{command}</code>
      <pre>{output}</pre>
      <p>{checks[selected][1]}</p>
    </div>
    <p className="scope">Advanced checks run locally in the CLI only. The two-tool MCP profile still provides ping and aggregate health readings. A connected client may forward readings.</p>
  </section>;
}
