// Test the built React entry without starting a listener or connecting to a backend.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium } from "playwright-core";

const origin = "http://127.0.0.1:8000";
const html = readFileSync(new URL("../dist/index.html", import.meta.url), "utf8")
  .replace('name="tb-session" content=""', 'name="tb-session" content="fixture"');
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
try {
  for (const width of [320, 375, 1280]) {
    const page = await browser.newPage({ viewport: { width, height: 780 }, serviceWorkers: "block" });
    const errors = [], calls = [];
    page.setDefaultTimeout(5000);
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/*", route => {
      const req = route.request();
      const url = new URL(req.url());
      const path = url.pathname;
      if (url.origin === origin && req.method() === "GET") {
        if (path === "/") return route.fulfill({ contentType: "text/html", body: html });
        if (/^\/assets\/[\w-]+\.(js|css)$/.test(path)) {
          return route.fulfill({ body: readFileSync(new URL("../dist"+path, import.meta.url)),
            contentType: path.endsWith(".js") ? "application/javascript" : "text/css" });
        }
        if (req.headers()["x-session-token"] === "fixture") {
          if (path === "/api/sys/health") return route.fulfill({ json: {
            cpu: {percent: 22}, memory: {percent: 45, available_mb: 4096},
            disk: {percent: 72, free_gb: 32}, uptime_hours: 4,
          } });
          const kind = path.match(/^\/api\/sys\/checks\/(ram|ram-names|graphics|warnings)$/)?.[1];
          if (kind) {
            calls.push(kind);
            if (kind === "warnings" && calls.length === 4) return route.fulfill({status:503,body:"PRIVATE"});
            return route.fulfill({json:{kind,rows:[{
              ram:"Process · 230 MiB","ram-names":"Editor · 230 MiB",
              graphics:"Adapter 1 · kernel driver amdgpu",warnings:"Kernel warning or error lines in sample: 0",
            }[kind]]}});
          }
        }
      }
      errors.push(path);
      return route.abort();
    });
    await page.goto(origin);
    const button = name => page.getByRole("button", { name, exact:true });
    await button("Check this computer").click();
    const ram = button("Which processes use RAM?");
    await ram.waitFor();
    assert.deepEqual(calls, []);
    await ram.press("Enter");
    const result = page.locator(".local-checks [role=status]");
    await result.getByText(/Process · 230 MiB/).waitFor();
    const toggle = page.getByLabel(/Show local process names/);
    await toggle.check();
    await ram.click();
    await result.getByText(/Editor/).waitFor();
    await toggle.uncheck();
    assert.equal(await result.textContent(), "");
    await button("Which graphics driver?").click();
    await result.getByText(/amdgpu/).waitFor();
    await button("Kernel warnings").click();
    await result.getByText(/Check unavailable/).waitFor();
    await button("Kernel warnings").click();
    await result.getByText(/sample: 0/).waitFor();
    await page.locator(".local-checks summary").press("Enter");
    assert.match(await page.locator(".local-checks details").innerText(), /cannot approve/);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    assert.deepEqual(calls, ["ram","ram-names","graphics","warnings","warnings"]);
    assert.deepEqual(errors, []);
    await page.close();
    console.log("React local checks passed", width);
  }
} finally {
  await browser.close();
}
