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

const anonymous = (route) => route.fulfill({ status: 401, contentType: "application/json",
  body: JSON.stringify({ login_url: "/api/auth/start?return_to=%2Faccount" }) });

async function openContext(origin, options = {}) {
  const context = await browser.newContext(options);
  await context.route("**/api/home", anonymous);
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && !/status of 401/.test(message.text())) errors.push(message.text());
  });
  page.on("response", (response) => {
    if (response.status() >= 400 && /\/assets\//.test(response.url())) errors.push(`${response.status()} ${response.url()}`);
  });
  await page.goto(origin, { waitUntil: "networkidle" });
  await page.evaluate(() => document.fonts.ready);
  if (options.javaScriptEnabled !== false) {
    assert.equal(await page.locator("[data-year]").textContent(), String(new Date().getFullYear()));
    assert.equal(await page.evaluate(() => "ready" in document.documentElement.dataset), true);
  }
  return { context, page, errors };
}

async function noOverflow(page) {
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "horizontal page overflow");
}

const windowsChrome = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36";
const phone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1";

const accountHome = (instances) => ({
  schema: "contextoctopus.home/1", account: { id: "account-1", email: "person@example.test", display_name: "Person" },
  instances, primary_instance_id: instances[0]?.id ?? null, next_action: "open_cockpit", catalog_version: 1, billing_mode: "preview",
});
const accountInstance = (changes = {}) => ({
  id: "oc-1", name: "Home OC", placement: "local", status: "ready", status_reason: "", cockpit_path: "/cockpit",
  version: "1.2.3", last_seen_at: null, plan_id: "free", activation_status: "free",
  enabled_components: ["core", "projects", "work", "expert_teams"], components_revision: 1, primary: true, ...changes,
});
const planCatalog = {
  schema: "contextoctopus.catalog/1", version: 1,
  plans: [
    { id: "free", name: "Free", audience: "", capabilities: [], self_serve: true, billing: null },
    { id: "personal_pro", name: "Personal Pro", audience: "", capabilities: [], self_serve: true, billing: { currency: "usd", amount_minor: 1900, interval: "month" } },
  ],
  components: ["core", "projects", "work", "expert_teams"].map((id) => ({ id, name: id, promise: id, required: id === "core", default_enabled: true })),
};

// The account page against a stand-in for the official account service: no real sign-in, no real OC.
async function checkAccount(origin) {
  const json = (body, status = 200) => (route) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
  async function open(session, { path = "account.html", locale = "en-US", viewport = { width: 1440, height: 1000 } } = {}) {
    const context = await browser.newContext({ viewport, locale });
    await context.route("**/api/home", session ? json(session) : anonymous);
    await context.route("**/api/home/catalog", json(planCatalog));
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(origin + path, { waitUntil: "networkidle" });
    return { context, page, errors };
  }

  const signIn = await open(null);
  assert.equal(await signIn.page.locator("h1").innerText(), "Welcome to ContextOctopus");
  assert.equal(await signIn.page.getByRole("link", { name: "Continue with Google or email" }).getAttribute("href"),
    `/api/auth/start?return_to=${encodeURIComponent(new URL(signIn.page.url()).pathname)}`);
  await signIn.page.screenshot({ path: resolve(screenshots, "account-sign-in.png") });
  assert.deepEqual(signIn.errors, []);
  await signIn.context.close();

  const empty = await open(accountHome([]));
  assert.equal(await empty.page.locator("h1").innerText(), "My OC");
  assert.equal(await empty.page.getByRole("link", { name: "Download OC" }).getAttribute("href"), "/#downloads");
  await empty.context.close();

  const server = accountInstance({ id: "oc-2", name: "Studio server", placement: "existing_server", status: "offline",
    cockpit_path: "https://oc.example.test/cockpit", primary: false });
  const mine = await open(accountHome([accountInstance(), server]));
  await noOverflow(mine.page);
  assert.equal(await mine.page.locator(".oc").count(), 2);
  assert.equal(await mine.page.getByRole("link", { name: "Open", exact: true }).getAttribute("href"), "/api/home/cockpits/oc-1/open");
  assert.equal(await mine.page.getByRole("link", { name: "Open in the OC app" }).getAttribute("href"),
    "contextoctopus://connect?origin=https%3A%2F%2Foc.example.test");
  assert.equal(await mine.page.locator('.status[data-state="offline"]').innerText(), "Offline");
  await mine.page.screenshot({ path: resolve(screenshots, "account-my-oc.png"), fullPage: true });
  await mine.page.getByRole("button", { name: "See Personal Pro" }).first().click();
  assert.match(await mine.page.locator("dialog[open]").innerText(), /\$19 a month/);
  assert.match(await mine.page.locator("dialog[open]").innerText(), /Free during the preview/);
  await mine.page.keyboard.press("Escape");
  assert.equal(await mine.page.locator("dialog[open]").count(), 0);
  await mine.page.getByRole("button", { name: "Change" }).first().click();
  assert.equal(await mine.page.locator("dialog[open] input[type=checkbox]").count(), 4);
  assert.equal(await mine.page.locator("dialog[open] input[type=checkbox]").first().isDisabled(), true);
  await mine.page.getByRole("button", { name: "Cancel" }).click();
  await mine.page.locator("[data-lang-toggle]").click();
  assert.equal(await mine.page.locator("h1").innerText(), "我的 OC");
  assert.equal(await mine.page.locator('.status[data-state="offline"]').innerText(), "离线");
  assert.deepEqual(mine.errors, []);
  await mine.context.close();

  const phoneAccount = await open(accountHome([accountInstance(), server]), { locale: "zh-CN", viewport: { width: 390, height: 844 } });
  await noOverflow(phoneAccount.page);
  assert.equal(await phoneAccount.page.locator("h1").innerText(), "我的 OC");
  await phoneAccount.page.screenshot({ path: resolve(screenshots, "account-my-oc-narrow-zh.png"), fullPage: true });
  await phoneAccount.context.close();

  // The link an installer shows: signed out it asks to sign in; signed in it asks one question.
  const claimSignedOut = await open(null, { path: "account.html#claim=ABCD-EFGH" });
  assert.equal(await claimSignedOut.page.locator("h1").innerText(), "One last step");
  assert.equal(new URL(claimSignedOut.page.url()).hash, "");
  await claimSignedOut.context.close();
  const claim = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: "en-US" });
  let accepted = null;
  await claim.route("**/api/home", json(accountHome([])));
  await claim.route("**/api/home/catalog", json(planCatalog));
  const claimPreview = { claim_id: "claim-1", instance_id: "oc-9", instance_name: "New laptop", placement: "local", version: "1.2.3",
    cockpit_location: "http://127.0.0.1:8787/cockpit",
    key_fingerprint: "0123456789abcdef0123", expires_at: new Date(Date.now() + 600_000).toISOString(), state: "pending" };
  await claim.route("**/api/home/claims/preview", json(claimPreview));
  await claim.route("**/api/home/claims/accept", (route) => {
    accepted = route.request().postDataJSON();
    return json({ ...claimPreview, state: "claimed" })(route);
  });
  const claimPage = await claim.newPage();
  await claimPage.goto(`${origin}account.html#claim=ABCD-EFGH`, { waitUntil: "networkidle" });
  assert.equal(await claimPage.locator("h1").innerText(), "Is this your OC?");
  const facts = await claimPage.locator(".facts").innerText();
  assert.match(facts, /New laptop/);
  assert.match(facts, /This computer only/);
  assert.match(facts, /0123456789abcdef/);
  assert.match(await claimPage.locator(".moment").innerText(), /never your work/);
  await claimPage.screenshot({ path: resolve(screenshots, "account-claim.png") });
  await claimPage.getByRole("button", { name: "Claim this OC" }).click();
  // A local OC: the app continues by itself; the page must not ask for another click back in the app.
  await claimPage.locator("h1", { hasText: "This OC is yours" }).waitFor();
  assert.match(await claimPage.locator(".moment").innerText(), /continues by itself/);
  assert.equal(await claimPage.getByRole("link", { name: "Open in the OC app" }).count(), 0);
  assert.deepEqual(accepted, { code: "ABCD-EFGH" });
  assert.equal(await claimPage.evaluate(() => sessionStorage.getItem("contextoctopus.pendingClaim")), null);
  await claimPage.screenshot({ path: resolve(screenshots, "account-claim-done.png") });
  await claimPage.getByRole("button", { name: "Go to my OC" }).click();
  await claimPage.locator("h1", { hasText: "My OC" }).waitFor();
  await claim.close();

  // A server OC: once claimed it can be handed straight to the OC app.
  const serverClaim = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: "zh-CN" });
  await serverClaim.route("**/api/home", json(accountHome([])));
  await serverClaim.route("**/api/home/catalog", json(planCatalog));
  const serverPreview = { ...claimPreview, instance_name: "Studio server", placement: "existing_server", cockpit_location: "https://oc.example.test/cockpit" };
  await serverClaim.route("**/api/home/claims/preview", json(serverPreview));
  await serverClaim.route("**/api/home/claims/accept", json({ ...serverPreview, state: "claimed" }));
  const serverClaimPage = await serverClaim.newPage();
  await serverClaimPage.goto(`${origin}account.html#claim=ABCD-EFGH`, { waitUntil: "networkidle" });
  assert.match(await serverClaimPage.locator(".facts").innerText(), /oc\.example\.test/);
  await serverClaimPage.getByRole("button", { name: "认领这个 OC" }).click();
  await serverClaimPage.locator("h1", { hasText: "这个 OC 已经属于你" }).waitFor();
  assert.equal(await serverClaimPage.getByRole("link", { name: "在 OC 应用中打开" }).getAttribute("href"),
    "contextoctopus://connect?origin=https%3A%2F%2Foc.example.test");
  await serverClaim.close();

  // The OC app's "connect my OC": signed out the intent survives sign-in; signed in it is one choice.
  const connectSignedOut = await open(null, { path: "account.html?intent=connect" });
  assert.match(await connectSignedOut.page.locator(".moment").innerText(), /choose the OC this computer should connect to/);
  assert.match(decodeURIComponent(await connectSignedOut.page.getByRole("link", { name: "Continue with Google or email" }).getAttribute("href")),
    /\?intent=connect$/);
  await connectSignedOut.context.close();
  const chooser = await open(accountHome([accountInstance(), server]), { path: "account.html?intent=connect" });
  assert.equal(await chooser.page.locator("h1").innerText(), "Which OC should this computer connect to?");
  assert.equal(await chooser.page.locator(".connect-list a").count(), 1);
  assert.equal(await chooser.page.locator('.connect-list a[data-connect="oc-2"]').getAttribute("href"),
    "contextoctopus://connect?origin=https%3A%2F%2Foc.example.test");
  assert.match(await chooser.page.locator(".moment").innerText(), /Not listed: Home OC/);
  await noOverflow(chooser.page);
  await chooser.page.screenshot({ path: resolve(screenshots, "account-connect-chooser.png") });
  await chooser.page.getByRole("button", { name: "Show my OC" }).click();
  assert.equal(await chooser.page.locator("h1").innerText(), "My OC");
  assert.equal(new URL(chooser.page.url()).search, "");
  assert.deepEqual(chooser.errors, []);
  await chooser.context.close();
  const nothingToConnect = await open(accountHome([accountInstance()]), { path: "account.html?intent=connect" });
  assert.equal(await nothingToConnect.page.locator("h1").innerText(), "No OC to connect to yet");
  assert.equal(await nothingToConnect.page.getByRole("link", { name: "Install on a server" }).getAttribute("href"), "/#linux-headless");
  await nothingToConnect.context.close();

  // The provider is unreachable: say so, and say that an existing OC is unaffected.
  const degraded = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: "en-US" });
  await degraded.route("**/api/home", (route) => route.fulfill({ status: 401, contentType: "application/json",
    body: JSON.stringify({ login_url: "/api/auth/start?return_to=%2Faccount", identity_upstream: "unreachable" }) }));
  const degradedPage = await degraded.newPage();
  await degradedPage.goto(`${origin}account.html`, { waitUntil: "networkidle" });
  assert.match(await degradedPage.locator(".moment .notice").innerText(), /An OC you already use keeps working/);
  assert.equal(await degradedPage.getByRole("link", { name: "Continue with Google or email" }).count(), 1);
  await degraded.close();
  report.push("account: sign-in, empty state, my OC list, plan and feature dialogs, claim review and its automatic continuation, connect-my-OC chooser, degraded sign-in notice, both languages, 390px");
}

try {
  browser = await chromium.launch({ headless: true });
  const server = await preview({ root, base, configFile: resolve(root, "vite.config.js"),
    preview: { host: "127.0.0.1", port: 0, strictPort: false }, logLevel: "warn" });
  servers.push(server);
  const origin = server.resolvedUrls.local[0];
  await checkHttp(origin.replace(/\/contextoctopus\/$/, "").replace(/\/$/, ""), { fullBytes: available });

  const { context, page, errors } = await openContext(origin, { viewport: { width: 1440, height: 1000 }, locale: "en-US", userAgent: windowsChrome });
  await noOverflow(page);
  assert.equal(await page.evaluate(() => document.documentElement.lang), "en");
  assert.equal(await page.locator("h1").innerText(), "Everything you do with AI.\nClear to see. Yours to keep.");
  assert.equal(await page.locator("[data-native-download]").count(),
    catalog.artifacts.filter((artifact) => artifact.available).length);
  assert.equal(await page.locator("[data-download-grid] .dl").count(), 3);
  // The main action is on the first screen and leads to the visitor's own installer, or to the list.
  const hero = page.locator("[data-hero-download]");
  assert(await hero.evaluate((element) => {
    const box = element.getBoundingClientRect();
    return box.top >= 0 && box.bottom <= innerHeight;
  }));
  if (available) {
    assert.equal(await hero.getAttribute("href"), catalog.artifacts[0].url);
    assert.equal(await hero.innerText(), "Download for Windows");
    assert.equal(await page.locator('[data-download-platform="windows"][data-recommended]').count(), 1);
  } else {
    assert.equal(await hero.getAttribute("href"), "#downloads");
    assert.equal(await hero.innerText(), "Download OC");
  }
  assert.equal(await page.getByText("Sign in", { exact: true }).first().isVisible(), true);
  assert.equal(await page.locator("[data-instance-form]").count(), 0);
  assert.equal(await page.locator("[data-release-question]").count(), catalog.channel === "dev-preview" ? 1 : 0);
  await page.screenshot({ path: resolve(screenshots, "wide.png"), fullPage: true });
  await page.screenshot({ path: resolve(screenshots, "wide-first-fold.png") });
  await page.locator("[data-download-grid] .download-integrity summary").last().click();
  const integrity = await page.locator("[data-download-grid] .download-integrity").last().innerText();
  assert(integrity.includes(`${catalog.artifacts[0].size.toLocaleString("en-US")} bytes`));
  assert(integrity.includes(catalog.artifacts[0].sha256));
  assert.match(await page.locator("#linux-headless").innerText(), /On your own server/);
  assert.equal(await page.locator('a[href$=".AppImage"], a[href$=".deb"], a[href$=".rpm"]').count(), 0);
  // One language at a time, and the choice survives a reload.
  assert.equal(await page.locator('h1 [lang="zh"]').isVisible(), false);
  await page.locator("[data-lang-toggle]").click();
  assert.equal(await page.evaluate(() => document.documentElement.lang), "zh-CN");
  assert.equal(await page.locator("h1").innerText(), "你和 AI 一起做的事，\n看得清，留得住。");
  assert.equal(await page.locator('h1 [lang="en"]').isVisible(), false);
  assert.match(await page.title(), /看得清，留得住/);
  await page.reload({ waitUntil: "networkidle" });
  assert.equal(await page.evaluate(() => document.documentElement.lang), "zh-CN");
  await noOverflow(page);
  await page.screenshot({ path: resolve(screenshots, "wide-zh.png"), fullPage: true });
  assert.deepEqual(errors, []);
  await context.close();
  report.push("wide 1440px: download-first layout, own-computer main action, checksum details, language switch persists");

  const chinese = await openContext(origin, { viewport: { width: 1440, height: 1000 }, locale: "zh-CN" });
  assert.equal(await chinese.page.evaluate(() => document.documentElement.lang), "zh-CN");
  assert.equal(await chinese.page.getByText("登录", { exact: true }).first().isVisible(), true);
  assert.deepEqual(chinese.errors, []);
  await chinese.context.close();
  const dark = await openContext(origin, { viewport: { width: 1440, height: 1000 }, colorScheme: "dark", locale: "en-US" });
  assert.equal(await dark.page.evaluate(() => getComputedStyle(document.body).backgroundColor), "rgb(11, 17, 23)");
  await dark.page.screenshot({ path: resolve(screenshots, "wide-dark.png"), fullPage: true });
  await dark.context.close();
  report.push("a Chinese browser opens in Chinese; a dark system opens dark");

  const serverContext = await browser.newContext();
  const serverPage = await serverContext.newPage();
  const serverModules = Object.fromEntries(await Promise.all(["bilingual.js", "server-install.js"].map(
    async (name) => [name, await readFile(resolve(root, "src", name), "utf8")])));
  await serverContext.route("https://fixture.test/**", (route) => {
    const name = new URL(route.request().url()).pathname.slice(1);
    return name in serverModules
      ? route.fulfill({ contentType: "text/javascript", body: serverModules[name] })
      : route.fulfill({ contentType: "text/html", body: "<!doctype html><html lang=\"en\"><body></body></html>" });
  });
  const serverBase = "https://oc.enjoyapier.cloud/releases/native/1.2.3/";
  const serverCatalog = {
    schema: "oc.server-acquisition/2", status: "available", reason: null, version: "1.2.3",
    release_id: "1.2.3-abcdefabcdef",
    official_origin: "https://oc.enjoyapier.cloud",
    command: "curl -fsSL https://oc.enjoyapier.cloud/install.sh | sudo bash",
    manifest: { url: `${serverBase}release.json`, sha256: "a".repeat(64) },
    signature: { url: `${serverBase}release.json.sig` },
    runtime: {
      "linux-x86_64": { url: `${serverBase}oc-runtime-1.2.3-linux-x86_64.tar.xz`, size: 123456789, sha256: "b".repeat(64) },
      "linux-arm64": { url: `${serverBase}oc-runtime-1.2.3-linux-arm64.tar.xz`, size: 123456789, sha256: "d".repeat(64) },
    },
    bootstrap: { size: 4096, sha256: "c".repeat(64) },
  };
  async function installationFixture({ failure = false, changed = false } = {}) {
    await serverPage.goto("https://fixture.test/");
    await serverPage.setContent(renderServerInstall(serverCatalog));
    await serverPage.evaluate(async ({ catalog, failure, changed }) => {
      const { wireServerInstall } = await import("https://fixture.test/server-install.js");
      window.copiedCommand = null;
      await wireServerInstall(document, {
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
  assert.match(await serverPage.locator("[data-server-status]").innerText(), /Copied/);
  for (const options of [{ failure: true }, { changed: true }]) {
    await installationFixture(options);
    assert.equal(await serverPage.locator("[data-server-copy]").count(), 0);
    assert.equal(await serverPage.locator("[data-server-command]").count(), 0);
    assert.equal(await serverPage.locator("[data-server-files]").count(), 0);
    assert.match(await serverPage.locator("[data-server-status]").innerText(), /cannot be confirmed/);
  }
  await serverContext.close();
  report.push("server install: copy works only for the confirmed command; an outage or a changed release removes the command");

  // A signed-in visitor's home is their own OC. A link to a part of this page is honoured as written.
  const signedIn = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: "en-US" });
  await signedIn.route("**/api/home", (route) => route.fulfill({ contentType: "application/json", body: "{}" }));
  await signedIn.route("**/account", (route) => route.fulfill({ contentType: "text/html", body: "<title>account fixture</title>" }));
  const signedPage = await signedIn.newPage();
  await signedPage.goto(origin, { waitUntil: "commit" });
  await signedPage.waitForURL(/\/account$/);
  await signedPage.goto(`${origin}#downloads`, { waitUntil: "networkidle" });
  assert.equal(new URL(signedPage.url()).hash, "#downloads");
  assert.equal(await signedPage.locator("[data-account-label]").innerText(), "My OC");
  assert.equal(await signedPage.locator("[data-native-download]").count(),
    catalog.artifacts.filter((artifact) => artifact.available).length);
  await signedIn.close();
  report.push("signed in: the bare home goes to the account; a link into the page stays and keeps its downloads");

  const narrow = await openContext(origin, { viewport: { width: 390, height: 844 }, locale: "en-US", userAgent: phone });
  await noOverflow(narrow.page);
  assert.match(await narrow.page.locator("[data-hero-note]").innerText(), /Open this page on your computer/);
  assert.equal(await narrow.page.locator("[data-hero-download]").getAttribute("href"), "#downloads");
  await narrow.page.screenshot({ path: resolve(screenshots, "narrow.png"), fullPage: true });
  await narrow.page.screenshot({ path: resolve(screenshots, "narrow-first-fold.png") });
  await narrow.page.locator("[data-lang-toggle]").click();
  await noOverflow(narrow.page);
  await narrow.page.setViewportSize({ width: 320, height: 740 });
  await noOverflow(narrow.page);
  await narrow.page.screenshot({ path: resolve(screenshots, "narrow-320-zh.png"), fullPage: true });
  assert.deepEqual(narrow.errors, []);
  await narrow.context.close();
  report.push("narrow 390px/320px: no horizontal overflow in either language; a phone is told to use a computer");

  const noJs = await openContext(origin, { javaScriptEnabled: false, viewport: { width: 1440, height: 1000 } });
  assert.equal(await noJs.page.locator("[data-native-download]").count(),
    catalog.artifacts.filter((artifact) => artifact.available).length);
  assert.equal(await noJs.page.evaluate(() => getComputedStyle(document.body).opacity), "1");
  assert.equal(await noJs.page.locator('h1 [lang="en"]').isVisible(), true);
  assert.equal(await noJs.page.locator('h1 [lang="zh"]').isVisible(), false);
  await noJs.context.close();
  report.push("no JavaScript: the page is visible in English and server-rendered download links remain usable");

  const outage = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: "en-US" });
  await outage.route("**/api/home", (route) => route.fulfill({ status: 503, body: "unavailable" }));
  await outage.route("**/downloads/catalog.json", (route) => route.fulfill({ status: 503, body: "unavailable" }));
  const outagePage = await outage.newPage();
  await outagePage.goto(origin, { waitUntil: "networkidle" });
  assert.equal(await outagePage.locator("[data-native-download]").count(), 0);
  assert.match(await outagePage.locator("[data-download-status]").innerText(), /cannot be confirmed/);
  assert.equal(await outagePage.locator("[data-hero-download]").getAttribute("href"), "#downloads");
  assert.equal(await outagePage.locator("h1").isVisible(), true);
  await outagePage.screenshot({ path: resolve(screenshots, "catalog-outage.png"), fullPage: true });
  await outage.close();
  report.push("catalog/account outage: downloads are withdrawn in plain words; the page itself still opens");

  const malformed = await browser.newContext({ locale: "en-US" });
  const invalidCatalog = structuredClone(catalog);
  invalidCatalog.artifacts[0].available = true;
  invalidCatalog.artifacts[0].url = "https://example.test/private-actions/download";
  await malformed.route("**/api/home", anonymous);
  await malformed.route("**/downloads/catalog.json", (route) => route.fulfill({
    contentType: "application/json", body: JSON.stringify(invalidCatalog),
  }));
  const invalidPage = await malformed.newPage();
  await invalidPage.goto(origin, { waitUntil: "networkidle" });
  assert.equal(await invalidPage.locator("[data-native-download]").count(), 0);
  assert.match(await invalidPage.locator("[data-download-status]").innerText(), /cannot be confirmed/);
  await malformed.close();
  report.push("invalid catalog/external download URL: fails closed without a private URL or redirect");

  await checkAccount(origin);

  const prior = { required: process.env.OC_DOWNLOADS_REQUIRED, directory: process.env.OC_DOWNLOAD_ARTIFACT_DIR };
  process.env.OC_DOWNLOADS_REQUIRED = "0";
  process.env.OC_DOWNLOAD_ARTIFACT_DIR = resolve(root, ".test-output-missing-artifacts");
  try {
    await build({ root, base, configFile: resolve(root, "vite.config.js"), logLevel: "warn",
      build: { outDir: unavailableDirectory, emptyOutDir: true } });
    const missingServer = await preview({ root, base, configFile: resolve(root, "vite.config.js"), logLevel: "warn",
      build: { outDir: unavailableDirectory }, preview: { host: "127.0.0.1", port: 0 } });
    servers.push(missingServer);
    const missing = await openContext(missingServer.resolvedUrls.local[0], { viewport: { width: 390, height: 844 }, locale: "en-US", userAgent: windowsChrome });
    assert.equal(await missing.page.locator("[data-native-download]").count(), 0);
    assert.equal(await missing.page.locator(".dl-unavailable:visible").count(), 3);
    assert.equal(await missing.page.locator("[data-hero-download]").getAttribute("href"), "#downloads");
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
    assert.equal(await recovery.page.locator("h1").isVisible(), true);
    await recovery.page.screenshot({ path: resolve(screenshots, "recovery.png"), fullPage: true });
    await recovery.context.close();
  } finally {
    if (prior.required === undefined) delete process.env.OC_DOWNLOADS_REQUIRED;
    else process.env.OC_DOWNLOADS_REQUIRED = prior.required;
    if (prior.directory === undefined) delete process.env.OC_DOWNLOAD_ARTIFACT_DIR;
    else process.env.OC_DOWNLOAD_ARTIFACT_DIR = prior.directory;
  }
  report.push("source-only production build/preview: all platforms unavailable, no fake link");
  report.push("relative-base recovery build/preview: fonts, scripts and the root catalog remain coherent");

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
