import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { mkdir, readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { createServer as createViteServer } from "vite";
import { fixture, payload } from "../../identity/tests/sharing-fixtures.mjs";
import { homeCatalog } from "../../identity/dist/src/home/catalog.js";
import { SharingHttp } from "../../identity/dist/src/sharing/http.js";
import { cookieFrom } from "../../identity/dist/src/session.js";

const require = createRequire(new URL("../../../frontend/client/host/package.json", import.meta.url));
const { chromium } = require("playwright");
const siteRoot = fileURLToPath(new URL("../", import.meta.url));

test("official account mailbox DOM uses the real Cookie Sharing HTTP/storage contract", { timeout: 120_000 }, async (t) => {
  const context = fixture();
  const runtime = join(context.directory, "browser-runtime");
  await mkdir(runtime, { mode: 0o700 });
  const savedEnv = { TEMP: process.env.TEMP, TMP: process.env.TMP, TMPDIR: process.env.TMPDIR };
  process.env.TEMP = runtime; process.env.TMP = runtime; process.env.TMPDIR = runtime;
  let browser, vite;
  let origin = "http://127.0.0.1";
  let enabled = true;
  const requests = [];
  context.advance(-2 * 86400_000);
  const expired = context.service.send(context.senderPrincipal, payload(context, {
    intent_id: "browser-expired", subject: "Expired package", expires_in_days: 1,
  })).item;
  context.advance(2 * 86400_000);
  const active = context.service.send(context.senderPrincipal, payload(context, {
    intent_id: "browser-active", subject: '<img src=x onerror="window.pwned=1">', body: "<script>window.pwned=1</script>\nPlain shared text",
  })).item;
  const revoked = context.service.send(context.senderPrincipal, payload(context, {
    intent_id: "browser-revoked", subject: "Revoked package",
  })).item;
  context.service.revoke(context.senderPrincipal, { share_id: revoked.id });
  context.service.send(context.senderPrincipal, payload(context, {
    intent_id: "browser-private-to-other", subject: "Not for recipient", recipients: [context.stranger.account.id],
  }));
  context.homeRepository.update((state) => {
    state.instances = state.instances.filter((instance) => instance.ownerAccountId !== context.recipient.account.id);
  });
  const respond = (res, status, body) => {
    res.writeHead(status, { "content-type": "application/json", "cache-control": "no-store" });
    res.end(JSON.stringify(body));
  };
  const api = createServer((req, res) => {
    (async () => {
      const url = new URL(req.url, "http://127.0.0.1");
      requests.push({ path: url.pathname, method: req.method, origin: req.headers.origin, site: req.headers["sec-fetch-site"] });
      if (url.pathname === "/api/home/catalog") return respond(res, 200, homeCatalog());
      if (url.pathname === "/api/home") {
        const account = context.home.authenticate(cookieFrom(req.headers.cookie, "oc_home_session"));
        return account ? respond(res, 200, context.home.home(account.id, "disabled"))
          : respond(res, 401, { login_url: "/api/auth/start?return_to=%2Faccount" });
      }
      const sharing = new SharingHttp(context.home, enabled ? context.service : null,
        enabled ? context.authenticator : null, origin);
      if (!(await sharing.handle(req, res, url))) respond(res, 404, { error: "not_found" });
    })().catch(() => { if (!res.headersSent) respond(res, 500, { error: "internal" }); else res.end(); });
  });
  try {
    await new Promise((resolve) => api.listen(0, "127.0.0.1", resolve));
    vite = await createViteServer({
      root: siteRoot, logLevel: "silent",
      server: { host: "127.0.0.1", port: 0, proxy: {
        "/api": { target: `http://127.0.0.1:${api.address().port}`, changeOrigin: false },
      } },
    });
    await vite.listen();
    origin = `http://127.0.0.1:${vite.httpServer.address().port}`;
    browser = await chromium.launch({ headless: true, downloadsPath: join(runtime, "downloads") });
    async function open(signedIn, viewport = { width: 1280, height: 1100 }) {
      const browserContext = await browser.newContext({ locale: "en-US", viewport, acceptDownloads: true });
      await browserContext.addCookies([{ name: "oc_home_session", value: signedIn.token, url: origin }]);
      await browserContext.grantPermissions(["clipboard-read", "clipboard-write"], { origin });
      const page = await browserContext.newPage();
      page.setDefaultTimeout(10_000);
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.goto(`${origin}/account.html`, { waitUntil: "networkidle" });
      return { browserContext, page, errors };
    }

    await t.test("no-instance recipient reads only authorized sent content, safe text, copies ID and explicitly downloads", async () => {
      const view = await open(context.recipient);
      try {
        const box = view.page.locator("[data-account-sharing]");
        await box.locator(`[data-share-id="${active.id}"]`).waitFor();
        assert.match(await view.page.locator("main").innerText(), /You do not have an OC yet/);
        assert.equal(await box.locator(".sharing-list li").count(), 3);
        assert.doesNotMatch(await box.innerText(), /Not for recipient/);
        assert.equal(requests.filter((entry) => entry.path === "/api/sharing/package").length, 0);
        await box.getByRole("button", { name: "Copy account ID", exact: true }).click();
        assert.equal(await view.page.evaluate(() => navigator.clipboard.readText()), context.recipient.account.id);
        await box.locator(`[data-share-id="${active.id}"]`).click();
        const detail = box.getByRole("article", { name: "Share details" });
        await detail.locator(".sharing-body").waitFor();
        assert.equal(await detail.locator("h3").textContent(), active.subject);
        assert.equal(await detail.locator(".sharing-body").textContent(), active.body);
        assert.equal(await detail.locator("img,script,iframe").count(), 0);
        assert.equal(await view.page.evaluate(() => window.pwned), undefined);
        assert.equal(await detail.getByRole("button", { name: "Revoke share", exact: true }).count(), 0);
        assert.equal(requests.filter((entry) => entry.path === "/api/sharing/package").length, 0);
        const downloadEvent = view.page.waitForEvent("download");
        await detail.getByRole("button", { name: "Download package", exact: true }).click();
        const download = await downloadEvent;
        assert.equal(download.suggestedFilename(), `${active.id}.ocpkg`);
        assert.deepEqual(await readFile(await download.path()), Buffer.from(payload(context).package_base64, "base64"));
        await detail.getByText("Package download started. Nothing has been installed or imported.", { exact: true }).waitFor();
        assert.equal(requests.filter((entry) => entry.path === "/api/sharing/package").length, 1);
        assert.match(await box.locator(".sharing-import").innerText(), /User center → Inbox/);
        assert.equal(await box.locator('a[href^="contextoctopus:"]').count(), 0);
        assert.deepEqual(view.errors, []);
      } finally { await view.browserContext.close(); }
    });

    await t.test("expired/revoked messages remain visible with downloads disabled and mobile has no overflow", async () => {
      const view = await open(context.recipient, { width: 390, height: 844 });
      try {
        const box = view.page.locator("[data-account-sharing]");
        for (const [record, label] of [[expired, "Expired"], [revoked, "Revoked"]]) {
          await box.locator(`[data-share-id="${record.id}"]`).click();
          const detail = box.getByRole("article", { name: "Share details" });
          await detail.getByText(label, { exact: true }).waitFor();
          assert.equal(await detail.getByRole("button", { name: "Download package", exact: true }).isDisabled(), true);
          assert.match(await detail.innerText(), /Expires at/);
          assert.match(await detail.innerText(), /Previously downloaded copies cannot be recalled/);
        }
        assert.equal(await view.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        assert.deepEqual(view.errors, []);
      } finally { await view.browserContext.close(); }
    });

    await t.test("sender preserves existing OC actions, views Sent and confirms a real same-origin revoke", async () => {
      const view = await open(context.sender);
      try {
        assert.equal(await view.page.locator(".oc").count(), 1);
        assert.equal(await view.page.locator(".oc .oc-actions a").first().getAttribute("href"),
          `/api/home/cockpits/${context.senderPrincipal.instanceId}/open`);
        const box = view.page.locator("[data-account-sharing]");
        await box.getByRole("button", { name: "Sent", exact: true }).click();
        await box.locator(`[data-share-id="${active.id}"]`).click();
        const detail = box.getByRole("article", { name: "Share details" });
        await detail.getByRole("button", { name: "Revoke share", exact: true }).click();
        assert.equal(context.service.item(context.senderPrincipal, active.id).item.revoked_at, null);
        await detail.getByRole("button", { name: "Confirm revoke", exact: true }).click();
        await detail.getByText("Revoked", { exact: true }).waitFor();
        assert.notEqual(context.service.item(context.senderPrincipal, active.id).item.revoked_at, null);
        const mutation = requests.filter((entry) => entry.path === "/api/sharing/revoke").at(-1);
        assert.equal(mutation.method, "POST");
        assert.equal(mutation.origin, origin);
        assert.equal(mutation.site, "same-origin");
        assert.equal(await detail.getByRole("button", { name: "Download package", exact: true }).isDisabled(), true);
        assert.deepEqual(view.errors, []);
      } finally { await view.browserContext.close(); }
    });

    await t.test("real disabled/503 and network failures show recoverable errors rather than an empty mailbox", async () => {
      enabled = false;
      const view = await open(context.recipient);
      try {
        const box = view.page.locator("[data-account-sharing]");
        await box.getByRole("alert").waitFor();
        assert.match(await box.innerText(), /Official sharing is not configured/);
        assert.doesNotMatch(await box.innerText(), /No received shares yet/);
        enabled = true;
        await box.getByRole("button", { name: "Try again", exact: true }).click();
        await box.locator(".sharing-list li").first().waitFor();
        await view.browserContext.route("**/api/sharing/mailbox?**", (route) => route.abort());
        await box.getByRole("button", { name: "Refresh sharing", exact: true }).click();
        await box.getByRole("alert").waitFor();
        assert.match(await box.innerText(), /This is not an empty mailbox/);
        await view.browserContext.unroute("**/api/sharing/mailbox?**");
        await box.getByRole("button", { name: "Try again", exact: true }).click();
        await box.getByRole("alert").waitFor({ state: "hidden" });
        assert.equal(await box.locator(".sharing-list li").count(), 3);
        assert.deepEqual(view.errors, []);
      } finally { enabled = true; await view.browserContext.close(); }
    });
    assert.equal(requests.some((entry) => entry.path === "/api/sharing/send"), false, "official Web must not offer Cookie Send");
  } finally {
    await browser?.close();
    await vite?.close();
    api.closeAllConnections();
    await new Promise((resolve) => api.close(resolve));
    for (const [name, value] of Object.entries(savedEnv)) {
      if (value === undefined) delete process.env[name]; else process.env[name] = value;
    }
    context.close();
  }
});
