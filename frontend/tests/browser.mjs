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

test("legacy actions can only be cancelled and failures are retryable", async () => {
  const requests = [];
  await page.route("**/api/sys/ask", route => route.fulfill({ json: {
    answer: "Synthetic execution claim", tool_calls: [],
    pending_action: { pending_id: "old-id", command: "private-marker" },
  } }));
  await page.route("**/api/sys/cancel", route => {
    requests.push(route.request().postDataJSON());
    return route.fulfill(requests.length === 1
      ? { status: 503, json: {} }
      : { json: { status: "revoked" } });
  });
  const box = page.getByLabel("Ask about your computer");
  await box.fill("Legacy request");
  await box.press("Enter");
  await page.getByText(/Nothing ran/).waitFor();
  assert.equal(await page.getByText(/private-marker|Synthetic execution claim/).count(), 0);
  assert.equal(await button("Allow").count(), 0);
  await button("Cancel").click();
  await page.getByText(/Cancellation could not be verified/).waitFor();
  await button("Cancel").click();
  await button("Cancel").waitFor({ state: "hidden" });
  assert.deepEqual(requests, [{ pending_id: "old-id" }, { pending_id: "old-id" }]);
});
