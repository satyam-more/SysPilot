import assert from "node:assert/strict";
import test from "node:test";
import { mountChecks } from "../src/pages/localChecks.js";

class Element {
  children = [];
  setAttribute(key, value) { this[key] = value; }
  append(child) { this.children.push(child); }
  replaceChildren() { this.children = []; }
  set textContent(value) { this.children = value ? [value] : []; }
  get textContent() { return this.children.map(x => x.textContent ?? x).join(""); }
}
globalThis.document = { createElement: () => new Element() };

function panel(request) {
  const host = new Element();
  const cleanup = mountChecks(host, request);
  const [, , controls, label, status, details] = host.children;
  const [ram, gpu, warnings] = controls.children;
  return { host, ram, gpu, warnings, toggle: label.children[0], status, details, cleanup };
}

test("explicit name selection, local guidance and clean unmount", async () => {
  const calls = [];
  const p = panel(async kind => {
    calls.push(kind);
    return {kind, rows: [kind === "ram-names" ? "Editor" : "Process"]};
  });
  assert.deepEqual(calls, []);
  await p.ram.onclick();
  assert.match(p.status.textContent, /Process.*malware/);
  p.toggle.checked = true;
  await p.ram.onclick();
  assert.match(p.status.textContent, /Editor/);
  p.toggle.onchange();
  assert.equal(p.status.textContent, "");
  await p.gpu.onclick();
  assert.match(p.status.textContent, /updates/);
  await p.warnings.onclick();
  assert.match(p.status.textContent, /15 nonempty/);
  assert.match(p.details.textContent, /cannot approve/);
  assert.deepEqual(calls, ["ram","ram-names","graphics","warnings"]);
  p.cleanup();
  assert.equal(p.host.textContent, "");
});

test("an older answer cannot replace a later check", async () => {
  let finish;
  const p = panel(kind => kind === "ram" ? new Promise(r => { finish = r; })
    : {kind, rows: ["amdgpu"]});
  const old = p.ram.onclick();
  await p.gpu.onclick();
  finish({kind:"ram",rows:["STALE"]});
  await old;
  assert.match(p.status.textContent, /amdgpu/);
  assert.doesNotMatch(p.status.textContent, /STALE/);
});

test("fail closed on errors, invalid shapes, mixed or oversized responses", async () => {
  for (const rows of [undefined, [], [123], ["x".repeat(97)], Array(9).fill("PRIVATE")]) {
    const p = panel(kind => ({kind,rows}));
    await p.ram.onclick();
    assert.match(p.status.textContent, /^Check unavailable/);
  }
  const p = panel(() => { throw Error("PRIVATE"); });
  await p.ram.onclick();
  assert.doesNotMatch(p.status.textContent, /PRIVATE/);
  const wrong = panel(() => ({kind:"ram-names",rows:["PRIVATE"]}));
  await wrong.ram.onclick();
  assert.match(wrong.status.textContent, /^Check unavailable/);
});
