// Run against the built UI on loopback. Use fresh browser contexts and stub every chat request.
import assert from "node:assert/strict";
import { after, afterEach, before, beforeEach, test } from "node:test";
import { chromium } from "playwright-core";

const origin = "http://127.0.0.1:8000";
let browser, page, asks, errors, reads;
const button = (name) => page.getByRole("button", { name, exact: true });

before(async () => {
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
});
after(async () => browser?.close());
beforeEach(async () => {
  asks = [];
  errors = [];
  reads = 0;
  page = await browser.newPage({ serviceWorkers: "block" });
  page.setDefaultTimeout(15000);
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin === origin) {
      if (url.pathname === "/api/sys/ask" && request.method() === "POST") {
        asks.push(request.postDataJSON());
        return route.fulfill({ json: {
          answer: "Fixture " + asks.length + " " + ".".repeat(4050),
          tool_calls: [], pending_action: null, iterations: 1,
        } });
      }
      if (request.method() === "GET") {
        if (url.pathname === "/api/sys/health") reads++;
        return route.continue();
      }
    }
    errors.push("Unexpected " + request.method() + " to " + url.pathname);
    return route.abort();
  });
  await page.goto(origin);
  await button("Check this computer").waitFor();
});
afterEach(async () => {
  await page?.close();
  assert.deepEqual(errors, []);
});

test("manual health check keeps its last reading across a failed refresh and retry", async () => {
  assert.equal(reads, 0);
  await button("Check this computer").click();
  await button("Refresh").waitFor();
  assert.equal(reads, 1);
  const meters = page.locator(".usage-meter");
  const original = await meters.allTextContents();
  assert.equal(original.length, 3);
  await page.route("**/api/sys/health", (r) => r.fulfill({ status: 503, json: {} }), { times: 1 });
  await button("Refresh").click();
  await page.getByText(/Last successful check/).waitFor();
  assert.deepEqual(await meters.allTextContents(), original);
  await button("Try again").click();
  await button("Refresh").waitFor();
  assert.equal(reads, 2);
  assert.equal(await page.getByRole("alert").count(), 0);
  assert.equal(asks.length, 0);
});

test("snapshot fits a narrow window with browser storage disabled", async () => {
  await page.setViewportSize({ width: 375, height: 790 });
  await page.addInitScript(() => Object.defineProperty(window, "localStorage", {
    get() { throw new Error("Storage unavailable"); },
  }));
  await page.reload();
  await button("Check this computer").click();
  await button("Refresh").waitFor();
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  assert(await page.locator(".snapshot").evaluate((el) => el.getBoundingClientRect().right <= innerWidth));
  await button("Settings").click();
  assert.equal(await page.getByLabel("API Key", { exact: true }).inputValue(), "");
});

test("a suggestion sends its own question even if there is a draft", async () => {
  await page.getByLabel("Ask about your computer").fill("Unsent draft");
  const question = "What's slowing down my computer?";
  await button(question).click();
  await page.getByText(/Fixture 1/).waitFor();
  assert.deepEqual(asks, [{ question, history: [] }]);
});

test("long conversations respect the server's history and message limits", async () => {
  const box = page.getByLabel("Ask about your computer");
  for (let n = 1; n <= 8; n++) {
    await box.fill("Question " + n);
    await box.press("Enter");
    await page.locator(".msg-assistant").nth(n - 1).getByText("Fixture " + n).waitFor();
  }
  assert.equal(asks.length, 8);
  assert.equal(asks[7].history.length, 12);
  assert.equal(asks[7].history[0].content, "Question 2");
  assert(asks.every((q) => q.history.every((t) => t.content.length <= 4000)));
});

function sample(cpu) {
  return {
    cpu: { percent: cpu, cores: 8 },
    memory: { percent: 50, available_mb: 4096 },
    disk: { percent: 60, free_gb: 120 },
    uptime_hours: 1234.5,
    disks: [{ mount: "/private/fixture" }],
  };
}

test("report contains only allowed percentages and clear forgets all readings", async () => {
  let cpu = 12;
  await page.route("**/api/sys/health", (r) => r.fulfill({ json: sample(cpu++) }));
  await button("Check this computer").click();
  await button("Refresh").click();
  await page.getByText("Last 2 readings", { exact: false }).waitFor();
  assert.equal(await page.locator(".usage-trend").count(), 3);
  await page.getByText("Preview report").click();
  const text = await page.getByLabel("Health report").inputValue();
  assert.equal(text, [
    "SysPilot | Local health summary",
    "2 readings, oldest to newest", "",
    "CPU usage (latest): 13%", "  Samples (%): 12, 13",
    "Memory usage (latest): 50%", "  Samples (%): 50, 50",
    "Root disk usage (latest): 60%", "  Samples (%): 60, 60",
  ].join("\n"));
  const file = page.getByRole("link", { name: "Save as text" });
  assert.equal(await file.getAttribute("href"), "data:text/plain;charset=utf-8," + encodeURIComponent(text));
  await button("Clear readings").click();
  await button("Check this computer").waitFor();
  assert.equal(await page.locator(".usage-meter, .snapshot-report").count(), 0);
  assert.deepEqual(asks, []);
});

test("invalid samples leave the latest reading intact and allow a manual retry", async () => {
  const series = [95, 120, 20];
  await page.route("**/api/sys/health", (r) => r.fulfill({ json: sample(series.shift()) }));
  await button("Check this computer").click();
  await page.getByText(/CPU use is high/).waitFor();
  await button("Refresh").click();
  await button("Try again").waitFor();
  await page.getByText(/Last successful check/).waitFor();
  assert.equal(await page.locator(".usage-meter strong").first().textContent(), "95%");
  await button("Try again").click();
  await page.getByText("Range 20–95%").waitFor();
  assert.equal(await page.locator(".snapshot-tips").count(), 0);
});

test("one-minute watch starts fresh, stops automatically and never invokes chat", async () => {
  await page.clock.install({ time: new Date("2026-01-01T10:00:00Z") });
  await page.reload();
  await page.clock.pauseAt(new Date("2026-01-01T10:01:00Z"));
  let count = 0;
  await page.route("**/api/sys/health", (r) => r.fulfill({ json: sample(++count === 1 ? 10 : 90) }));
  await button("Check this computer").click();
  await button("Watch 1 min").click();
  await page.getByText(/CPU use is high/).waitFor();
  for (let i = 2; i <= 12; i++) {
    await page.clock.runFor(5000);
    await page.getByText("Last " + i + " readings", { exact: false }).waitFor();
  }
  await page.getByText(/CPU use was high for three checks/).waitFor();
  await page.clock.runFor(5000);
  await page.getByText("One-minute watch complete.").waitFor();
  await page.clock.runFor(15000);
  assert.equal(count, 13);
  assert.deepEqual(asks, []);
});

test("a hidden window stops the watch and keeps its last result", async () => {
  let count = 0;
  await page.route("**/api/sys/health", (r) => r.fulfill({ json: sample(++count) }));
  await button("Check this computer").click();
  await button("Watch 1 min").click();
  await page.locator(".usage-meter strong").filter({ hasText: /^2%$/ }).waitFor();
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", { configurable: true, value: true });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await page.getByText(/Watch stopped while the window was hidden/).waitFor();
  await button("Refresh").waitFor();
  assert.equal(await page.locator(".usage-meter strong").first().textContent(), "2%");
});
