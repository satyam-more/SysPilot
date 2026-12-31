// Framework-independent DOM rendering keeps untrusted values in text nodes.
const options = [
  ["ram", "Which processes use RAM?", "Compare resident memory across the top five visible processes. Save work and close unused apps normally. High usage alone cannot prove malware."],
  ["graphics", "Which graphics driver?", "This is the kernel binding reported by PCI. Unknown can mean an unrecognized label. Check your distribution’s driver settings before making changes. This does not check for updates."],
  ["warnings", "Kernel warnings", "At most 15 nonempty warning or error lines are counted. Compare recurring symptoms with the system log locally. Zero lines cannot rule out problems."],
];

function add(parent, tag, text = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}

export function mountChecks(host, request) {
  host.className = "local-checks";
  add(host, "h3", "Investigate this computer");
  add(host, "p", "Choose one fresh local check. No AI or automatic changes.");
  const controls = add(host, "div");
  const names = add(host, "label");
  const toggle = add(names, "input");
  toggle.type = "checkbox";
  names.append(" Show local process names on RAM check (may be sensitive)");
  const result = add(host, "div");
  result.setAttribute("role", "status");
  result.setAttribute("aria-atomic", "true");
  let current;
  function clear() {
    current?.abort();
    result.replaceChildren();
  }
  toggle.onchange = clear;
  for (const [key, label, advice] of options) {
    const button = add(controls, "button", label);
    button.type = "button";
    button.onclick = async () => {
      clear();
      const kind = key === "ram" && toggle.checked ? "ram-names" : key;
      const controller = new AbortController();
      current = controller;
      result.textContent = "Checking locally…";
      try {
        const data = await request(kind, controller.signal);
        if (controller.signal.aborted) return;
        if (data.kind !== kind || !Array.isArray(data.rows) || !data.rows.length ||
            data.rows.length > 8 || data.rows.some(r => typeof r !== "string" || !r || r.length > 96)) {
          throw new Error();
        }
        result.replaceChildren();
        add(result, "strong", label);
        const list = add(result, "ol");
        for (const row of data.rows) add(list, "li", row);
        add(result, "p", advice);
      } catch {
        if (!controller.signal.aborted) {
          result.textContent = "Check unavailable. Verify local access or required utilities, then select the check again.";
        }
      }
    };
  }
  const help = add(host, "details");
  add(help, "summary", "What can I do in the terminal?");
  add(help, "p", "The browser, AI and MCP cannot approve or run these actions.");
  add(help, "p", "Alpha.9 · Save a private load summary after reviewing its exact contents and confirming in a terminal. Process preview only explains the risk of stopping a selected PID. It sends no signal.");
  add(help, "p", "Development checkout · The managed sampler can stop only its own short load check after terminal confirmation.");
  return () => { clear(); host.replaceChildren(); };
}
