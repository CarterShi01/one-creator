import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createRequire } from "node:module";
import { mkdir, readFile, rm } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { build, createServer, preview } from "vite";
import { renderServerInstall } from "../src/server-install.js";

const root = fileURLToPath(new URL("../", import.meta.url));
const desktopRequire = createRequire(new URL("../../../frontend/client/host/package.json", import.meta.url));
const { chromium } = desktopRequire("playwright");
const screenshots = resolve(root, "test-results", "website");
await mkdir(screenshots, { recursive: true });
const catalog = JSON.parse(await readFile(resolve(root, "dist", "downloads", "catalog.json"), "utf8"));
const builtHtml = await readFile(resolve(root, "dist", "index.html"), "utf8");
const base = builtHtml.match(/<script[^>]+src="([^"]*)assets\//)?.[1] || "/";
const available = catalog.artifacts.every((artifact) => artifact.available);
const unavailableDirectory = resolve(root, `.test-output-unavailable-${process.pid}`);
const recoveryDirectory = resolve(root, `.test-output-recovery-${process.pid}`);
let browser;
const servers = [];
const report = [];

async function checkHttp(origin, { fullBytes = false } = {}) {
  const response = await fetch(origin + "/downloads/catalog.json");
  assert.equal(response.status, 200);
  const published = await response.json();
  for (const artifact of published.artifacts) {
    if (!artifact.available) continue;
    const range = await fetch(origin + artifact.url, { headers: { Range: "bytes=0-63" } });
    assert.equal(range.status, 206);
    assert.equal(range.headers.get("content-range"), `bytes 0-63/${artifact.size}`);
    assert.equal(range.headers.get("content-disposition"), `attachment; filename="${artifact.filename}"`);
    assert.equal(range.headers.get("content-type"), artifact.contentType);
    assert.equal((await range.arrayBuffer()).byteLength, 64);
    if (fullBytes) {
      const download = await fetch(origin + artifact.url);
      assert.equal(download.status, 200);
      const digest = createHash("sha256");
      let size = 0;
      for await (const chunk of download.body) { digest.update(chunk); size += chunk.length; }
      assert.equal(size, artifact.size);
      assert.equal(digest.digest("hex"), artifact.sha256);
      report.push(`preview real bytes: ${artifact.filename} · ${size} bytes · SHA-256 matched`);
    }
  }
}

async function openContext(origin, options = {}) {
  const context = await browser.newContext(options);
  await context.route("**/api/me", (route) => route.fulfill({
    contentType: "application/json", body: '{"authed":false}',
  }));
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("response", (response) => {
    if (response.status() >= 400 && /\/assets\//.test(response.url())) errors.push(`${response.status()} ${response.url()}`);
  });
  await page.goto(origin, { waitUntil: "networkidle" });
  await page.evaluate(() => document.fonts.ready);
  if (options.javaScriptEnabled !== false) assert.equal(await page.locator("[data-year]").textContent(), String(new Date().getFullYear()));
  return { context, page, errors };
}

async function noOverflow(page) {
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "horizontal page overflow");
}

try {
  browser = await chromium.launch({ headless: true });
  const server = await preview({ root, base, configFile: resolve(root, "vite.config.js"),
    preview: { host: "127.0.0.1", port: 0, strictPort: false }, logLevel: "warn" });
  servers.push(server);
  const origin = server.resolvedUrls.local[0];
  await checkHttp(origin.replace(/\/contextoctopus\/$/, "").replace(/\/$/, ""), { fullBytes: available });

  const { context, page, errors } = await openContext(origin, { viewport: { width: 1440, height: 1000 } });
  await noOverflow(page);
  assert.equal(await page.locator("h1").innerText(), "Keep the work.\nChange the agent.");
  assert.equal(await page.locator("[data-download-cta]").count(), 3);
  assert.equal(await page.locator("[data-native-download]").count(), available ? 3 : 0);
  assert.equal(await page.locator(".desktop-window").isVisible(), true);
  const sourceReleaseNote = page.locator("[data-source-release-note]");
  if (catalog.channel === "stable") assert.equal(await sourceReleaseNote.count(), 0);
  else {
    assert.equal(await sourceReleaseNote.count(), 1);
    const note = await sourceReleaseNote.innerText();
    assert(note.includes(`v${catalog.version}`));
    assert.match(note, catalog.channel === "dev-preview" ? /installers predate the Agent-led setup/ : /published for native acceptance/);
  }
  assert.equal(await page.locator("text=Open Console").count(), 0);
  assert(await page.locator("[data-download-cta]").first().evaluate((element) => {
    const box = element.getBoundingClientRect();
    return box.top >= 0 && box.bottom <= innerHeight;
  }));
  await page.screenshot({ path: resolve(screenshots, "wide.png"), fullPage: true });
  await page.screenshot({ path: resolve(screenshots, "wide-first-fold.png") });
  await page.locator(".download-integrity summary").first().click();
  const integrity = await page.locator(".download-integrity").first().innerText();
  assert(integrity.includes(`${catalog.artifacts[0].size.toLocaleString("en-US")} bytes`));
  assert(integrity.includes(catalog.artifacts[0].sha256));
  await page.locator("#instance-url").fill("http://remote.example.test");
  await page.locator('[data-instance-form] button[type="submit"]').click();
  assert.match(await page.locator("[data-instance-error]").innerText(), /Use HTTPS/);
  assert.equal(await page.locator("#instance-url").getAttribute("aria-invalid"), "true");
  await page.locator("#instance-url").fill("https://selected.example.test");
  await page.locator("[data-agent-instruction-copy]").click();
  assert.match(await page.locator("[data-agent-instruction]").innerText(), /https:\/\/selected\.example\.test\/api\/setup/);
  assert.match(await page.locator("[data-agent-instruction]").innerText(), /--mcp-only/);
  assert.match(await page.locator("#linux-headless").innerText(), /There is no Linux native desktop download/);
  assert.equal(await page.locator('a[href$=".AppImage"], a[href$=".deb"], a[href$=".rpm"]').count(), 0);
  await page.locator("#instance-url").fill("https://user:secret@private.example.test");
  await page.locator("[data-agent-instruction-copy]").click();
  assert.equal(await page.locator("[data-agent-instruction]").isHidden(), true);
  assert.match(await page.locator("[data-agent-instruction-status]").innerText(), /without credentials/);
  await context.route("https://work.example.test/cockpit", (route) => route.fulfill({
    contentType: "text/html", body: "<h1>Existing Workspace</h1>",
  }));
  await page.locator("#instance-url").fill("https://work.example.test");
  await Promise.all([page.waitForURL("https://work.example.test/cockpit"), page.locator('[data-instance-form] button[type="submit"]').click()]);
  assert.deepEqual(errors, []);
  await context.close();
  report.push("wide 1440px: download-first layout, checksum details, endpoint validation/direct Workspace navigation");

  const serverContext = await browser.newContext();
  const serverPage = await serverContext.newPage();
  const serverSource = await readFile(resolve(root, "src", "server-install.js"), "utf8");
  const serverBase = "https://oc.enjoyapier.cloud/releases/native/1.2.3/";
  const serverCatalog = {
    schema: "oc.server-acquisition/2", status: "available", reason: null, version: "1.2.3",
    release_id: "1.2.3-abcdefabcdef",
    official_origin: "https://oc.enjoyapier.cloud",
    command: "curl -fsSL https://oc.enjoyapier.cloud/install.sh | sudo bash",
    manifest: { url: `${serverBase}release.json`, sha256: "a".repeat(64) },
    signature: { url: `${serverBase}release.json.sig` },
    runtime: {
      "linux-x86_64": { url: `${serverBase}oc-runtime-1.2.3-linux-x86_64.tar.gz`, size: 123456789, sha256: "b".repeat(64) },
      "linux-arm64": { url: `${serverBase}oc-runtime-1.2.3-linux-arm64.tar.gz`, size: 123456789, sha256: "d".repeat(64) },
    },
    bootstrap: { size: 4096, sha256: "c".repeat(64) },
  };
  async function installationFixture({ failure = false, changed = false } = {}) {
    await serverPage.setContent(renderServerInstall(serverCatalog));
    await serverPage.addScriptTag({ type: "module", content: `${serverSource}\nwindow.testServerInstall = wireServerInstall;` });
    await serverPage.evaluate(async ({ catalog, failure, changed }) => {
      window.copiedCommand = null;
      await window.testServerInstall(document, {
        fetchCatalog: async () => ({
          ok: !failure, headers: { get: () => failure ? "text/html" : "application/json" },
          json: async () => changed ? { ...catalog, version: "1.2.4" } : catalog,
        }),
        clipboard: { writeText: async (text) => { window.copiedCommand = text; } },
      });
    }, { catalog: serverCatalog, failure, changed });
  }
  await installationFixture();
  assert.equal(await serverPage.locator("[data-server-copy]").isEnabled(), true);
  await serverPage.locator("[data-server-copy]").click();
  assert.equal(await serverPage.evaluate(() => window.copiedCommand), serverCatalog.command);
  assert.match(await serverPage.locator("[data-server-status]").innerText(), /SSH terminal/);
  for (const options of [{ failure: true }, { changed: true }]) {
    await installationFixture(options);
    assert.equal(await serverPage.locator("[data-server-copy]").isDisabled(), true);
    assert.equal(await serverPage.locator("[data-server-files]").count(), 0);
    assert.equal(await serverPage.locator("[data-server-command]").innerText(), "Installation unavailable.");
  }
  await serverContext.close();
  report.push("Linux center: verified copy command; HTML catalog outage and changed release remove all installation actions");

  const signedIn = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await signedIn.route("**/api/me", (route) => route.fulfill({ contentType: "application/json", body: '{"authed":true}' }));
  let protectedRequests = 0;
  await signedIn.route("**/api/home", (route) => { protectedRequests += 1; return route.abort(); });
  const signedPage = await signedIn.newPage();
  await signedPage.goto(origin, { waitUntil: "networkidle" });
  assert.equal(await signedPage.locator("[data-account-label]").innerText(), "My account");
  assert.equal(await signedPage.locator("[data-download-cta]").count(), 3);
  assert.equal(await signedPage.locator("[data-native-download]").count(), available ? 3 : 0);
  assert.equal(protectedRequests, 0);
  assert.equal(await signedPage.getByText("Open Console", { exact: true }).count(), 0);
  await signedPage.screenshot({ path: resolve(screenshots, "signed-in.png") });
  await signedIn.close();
  report.push("authenticated session: downloads unchanged; no protected Home request");

  const narrow = await openContext(origin, { viewport: { width: 390, height: 844 },
    userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15" });
  await noOverflow(narrow.page);
  assert.match(await narrow.page.locator("[data-platform-hint]").innerText(), /Choose Apple Silicon or Intel/);
  await narrow.page.screenshot({ path: resolve(screenshots, "narrow.png"), fullPage: true });
  await narrow.page.screenshot({ path: resolve(screenshots, "narrow-first-fold.png") });
  await narrow.page.locator("[data-nav-toggle]").click();
  assert.equal(await narrow.page.locator("[data-nav-toggle]").getAttribute("aria-expanded"), "true");
  await narrow.page.keyboard.press("Escape");
  assert.equal(await narrow.page.locator("[data-nav-toggle]").getAttribute("aria-expanded"), "false");
  assert.equal(await narrow.page.locator("[data-nav-toggle]").evaluate((element) => element === document.activeElement), true);
  await narrow.page.keyboard.press("Tab");
  await narrow.page.keyboard.press("Shift+Tab");
  assert.equal(await narrow.page.locator("[data-nav-toggle]").evaluate((element) => element === document.activeElement), true);
  await narrow.page.setViewportSize({ width: 320, height: 740 });
  await noOverflow(narrow.page);
  await narrow.page.screenshot({ path: resolve(screenshots, "narrow-320.png"), fullPage: true });
  assert.deepEqual(narrow.errors, []);
  await narrow.context.close();
  report.push("narrow 390px/320px: no horizontal overflow; keyboard menu/Escape; Safari architecture stays explicit");

  const noJs = await openContext(origin, { javaScriptEnabled: false, viewport: { width: 1440, height: 1000 } });
  assert.equal(await noJs.page.locator("[data-native-download]").count(), available ? 3 : 0);
  await noJs.context.close();
  report.push("no JavaScript: server-rendered verified download links remain usable");

  const outage = await browser.newContext({ viewport: { width: 390, height: 844 } });
  await outage.route("**/api/me", (route) => route.fulfill({ status: 503, body: "unavailable" }));
  await outage.route("**/downloads/catalog.json", (route) => route.fulfill({ status: 503, body: "unavailable" }));
  const outagePage = await outage.newPage();
  await outagePage.goto(origin, { waitUntil: "networkidle" });
  assert.equal(await outagePage.locator("[data-native-download]").count(), 0);
  assert.match(await outagePage.locator("[data-download-status]").innerText(), /Cannot verify/);
  assert.equal(await outagePage.locator("[data-instance-form]").count(), 1);
  await outagePage.screenshot({ path: resolve(screenshots, "catalog-outage.png"), fullPage: true });
  await outage.close();
  report.push("catalog/account outage: explicit unavailable downloads, browser-access form preserved");

  const malformed = await browser.newContext();
  const invalidCatalog = structuredClone(catalog);
  invalidCatalog.artifacts[0].available = true;
  invalidCatalog.artifacts[0].url = "https://example.test/private-actions/download";
  await malformed.route("**/api/me", (route) => route.fulfill({ contentType: "application/json", body: '{"authed":false}' }));
  await malformed.route("**/downloads/catalog.json", (route) => route.fulfill({
    contentType: "application/json", body: JSON.stringify(invalidCatalog),
  }));
  const invalidPage = await malformed.newPage();
  await invalidPage.goto(origin, { waitUntil: "networkidle" });
  assert.equal(await invalidPage.locator("[data-native-download]").count(), 0);
  assert.match(await invalidPage.locator("[data-download-status]").innerText(), /Cannot verify/);
  await malformed.close();
  report.push("invalid catalog/external download URL: fails closed without a private URL or redirect");

  const prior = { required: process.env.OC_DOWNLOADS_REQUIRED, directory: process.env.OC_DOWNLOAD_ARTIFACT_DIR };
  process.env.OC_DOWNLOADS_REQUIRED = "0";
  process.env.OC_DOWNLOAD_ARTIFACT_DIR = resolve(root, ".test-output-missing-artifacts");
  try {
    await build({ root, base, configFile: resolve(root, "vite.config.js"), logLevel: "warn",
      build: { outDir: unavailableDirectory, emptyOutDir: true } });
    const missingServer = await preview({ root, base, configFile: resolve(root, "vite.config.js"), logLevel: "warn",
      build: { outDir: unavailableDirectory }, preview: { host: "127.0.0.1", port: 0 } });
    servers.push(missingServer);
    const missing = await openContext(missingServer.resolvedUrls.local[0], { viewport: { width: 390, height: 844 } });
    assert.equal(await missing.page.locator("[data-native-download]").count(), 0);
    assert.equal(await missing.page.getByText("Download unavailable", { exact: true }).count(), 3);
    await missing.page.screenshot({ path: resolve(screenshots, "unavailable.png"), fullPage: true });
    await missing.context.close();
    await build({ root, base: "./", configFile: resolve(root, "vite.config.js"), logLevel: "warn",
      build: { outDir: recoveryDirectory, emptyOutDir: true } });
    const recoveryServer = await preview({ root, base: "./", configFile: resolve(root, "vite.config.js"), logLevel: "warn",
      build: { outDir: recoveryDirectory }, preview: { host: "127.0.0.1", port: 0 } });
    servers.push(recoveryServer);
    const recovery = await openContext(recoveryServer.resolvedUrls.local[0], { viewport: { width: 390, height: 844 } });
    await noOverflow(recovery.page);
    assert.deepEqual(recovery.errors, []);
    assert.equal(await recovery.page.locator("[data-instance-form]").count(), 1);
    await recovery.page.screenshot({ path: resolve(screenshots, "recovery.png"), fullPage: true });
    await recovery.context.close();
  } finally {
    if (prior.required === undefined) delete process.env.OC_DOWNLOADS_REQUIRED;
    else process.env.OC_DOWNLOADS_REQUIRED = prior.required;
    if (prior.directory === undefined) delete process.env.OC_DOWNLOAD_ARTIFACT_DIR;
    else process.env.OC_DOWNLOAD_ARTIFACT_DIR = prior.directory;
  }
  report.push("source-only production build/preview: all platforms unavailable, no fake link");
  report.push("relative-base recovery build/preview: fonts, scripts, direct browser access and root catalog remain coherent");

  const dev = await createServer({ root, base, configFile: resolve(root, "vite.config.js"), logLevel: "warn",
    server: { host: "127.0.0.1", port: 0 } });
  servers.push(dev);
  await dev.listen();
  await checkHttp(dev.resolvedUrls.local[0].replace(/\/contextoctopus\/$/, "").replace(/\/$/, ""));
  report.push("actual Vite dev and preview HTTP: catalog plus native Content-Type/attachment and byte ranges");
  console.log(report.map((line) => `✓ ${line}`).join("\n"));
  console.log(`Screenshots: ${screenshots}`);
} finally {
  await browser?.close();
  for (const server of servers.reverse()) {
    if (typeof server.close === "function") await server.close();
    else await new Promise((resolve) => server.httpServer.close(resolve));
  }
  await rm(unavailableDirectory, { recursive: true, force: true });
  await rm(recoveryDirectory, { recursive: true, force: true });
}
