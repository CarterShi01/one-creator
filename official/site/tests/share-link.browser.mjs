import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { mkdir } from "node:fs/promises";
import { createServer } from "node:http";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { createServer as createViteServer } from "vite";
import { fixture } from "../../identity/tests/sharing-fixtures.mjs";
import { resourcePackage, resourcePayload } from "../../identity/tests/support/resource-package.mjs";
import { SharingHttp } from "../../identity/dist/src/sharing/http.js";
import { cookieFrom } from "../../identity/dist/src/session.js";

const require = createRequire(new URL("../../../frontend/client/host/package.json", import.meta.url));
const { chromium } = require("playwright");
const { appLink } = require("../../../frontend/client/host/lib/app-link.cjs");
const siteRoot = fileURLToPath(new URL("../", import.meta.url));

test("official share link journey uses real account ACL, snapshot storage and target-instance links", { timeout: 180_000 }, async (t) => {
  const context = fixture();
  const runtime = join(context.directory, "share-browser");
  await mkdir(runtime, { mode: 0o700 });
  const saved = { TEMP: process.env.TEMP, TMP: process.env.TMP, TMPDIR: process.env.TMPDIR };
  process.env.TEMP = runtime; process.env.TMP = runtime; process.env.TMPDIR = runtime;
  const resource = resourcePackage([
    ["notes/分享.md", '<script>window.pwned=1</script>\n中文分享内容'],
    ["resources/binary.bin", Buffer.from([0, 255])],
    ["resources/large.txt", Buffer.alloc(64 * 1024 + 1, 120)],
  ]);
  context.advance(-2 * 86400_000);
  const expired = context.service.send(context.senderPrincipal, resourcePayload(context, resource, {
    intent_id: "expired-link", expires_in_days: 1,
  })).item;
  context.advance(2 * 86400_000);
  const active = context.service.send(context.senderPrincipal, resourcePayload(context, resource)).item;
  const both = context.service.send(context.senderPrincipal, resourcePayload(context, resource, {
    intent_id: "two-authorized-viewers", recipients: [context.recipient.account.id, context.stranger.account.id],
  })).item;
  const noOc = context.service.send(context.senderPrincipal, resourcePayload(context, resource, {
    intent_id: "recipient-with-no-oc", recipients: [context.stranger.account.id],
  })).item;
  const revoked = context.service.send(context.senderPrincipal, resourcePayload(context, resource, {
    intent_id: "revoked-link", subject: "Revoked share",
  })).item;
  context.service.revoke(context.senderPrincipal, { share_id: revoked.id });
  const requests = [];
  let origin = "http://127.0.0.1", browser, vite;
  const respond = (res, status, body) => {
    res.writeHead(status, { "content-type": "application/json", "cache-control": "no-store" });
    res.end(JSON.stringify(body));
  };
  const api = createServer((req, res) => {
    (async () => {
      const url = new URL(req.url, origin);
      requests.push({ path: url.pathname, method: req.method });
      if (url.pathname === "/api/home") {
        const account = context.home.authenticate(cookieFrom(req.headers.cookie, "oc_home_session"));
        return account ? respond(res, 200, context.home.home(account.id, "disabled"))
          : respond(res, 401, { login_url: "/api/auth/start?return_to=%2Faccount" });
      }
      if (!(await new SharingHttp(context.home, context.service, context.authenticator, origin).handle(req, res, url))) {
        respond(res, 404, { error: "not_found" });
      }
    })().catch((error) => res.destroy(error));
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
    browser = await chromium.launch({ headless: true });
    async function open(account, item = active, width = 1280) {
      const view = await browser.newContext({ locale: "en-US", viewport: { width, height: 1000 } });
      if (account) await view.addCookies([{ name: "oc_home_session", value: account.token, url: origin }]);
      await view.grantPermissions(["clipboard-read", "clipboard-write"], { origin });
      const page = await view.newPage(), errors = [];
      page.setDefaultTimeout(10_000);
      page.on("pageerror", (error) => errors.push(error.message));
      await page.goto(`${origin}/share/${item.id}`, { waitUntil: "networkidle" });
      return { view, page, errors };
    }

    await t.test("anonymous login preserves the exact share URL without fetching package content", async () => {
      const before = requests.filter((request) => request.path === "/api/sharing/preview").length;
      const { view, page, errors } = await open(null);
      try {
        await page.getByRole("heading", { name: "Open a shared resource" }).waitFor();
        const href = await page.getByRole("link", { name: "Continue with Google or email" }).getAttribute("href");
        assert.equal(new URL(href, origin).searchParams.get("return_to"), `/share/${active.id}`);
        assert.equal(requests.filter((request) => request.path === "/api/sharing/preview").length, before);
        assert.deepEqual(errors, []);
      } finally { await view.close(); }
    });
    await t.test("forwarding the URL to another account never reveals content", async () => {
      const { view, page, errors } = await open(context.stranger);
      try {
        await page.getByRole("heading", { name: "This share is unavailable" }).waitFor();
        assert.doesNotMatch(await page.locator("main").innerText(), /中文分享内容|A private snapshot/);
        assert.equal(await page.locator(".share-file-text,.share-targets").count(), 0);
        assert.deepEqual(errors, []);
      } finally { await view.close(); }
    });
    await t.test("recipient reads safe content, copies canonical URL and chooses an owned target OC", async () => {
      const { view, page, errors } = await open(context.recipient);
      try {
        const article = page.getByRole("article", { name: "Shared resource", exact: true });
        await article.locator(".share-file-text").waitFor();
        assert.match(await article.locator(".share-file-text").innerText(), /<script>window.pwned=1<\/script>/);
        assert.equal(await article.locator(".share-file-text script,.share-file-text img,.share-file-text iframe").count(), 0);
        assert.equal(await page.evaluate(() => window.pwned), undefined);
        const screenshots = join(siteRoot, "test-results", "share-link");
        await mkdir(screenshots, { recursive: true });
        await page.screenshot({ path: join(screenshots, "desktop.png"), fullPage: true });
        await page.getByRole("button", { name: "Copy share link", exact: true }).click();
        assert.equal(await page.evaluate(() => navigator.clipboard.readText()), `${origin}/share/${active.id}`);
        await page.getByLabel("Choose a file").selectOption("resources/binary.bin");
        await page.getByText("This is a binary file. It is not executed or embedded in this page.", { exact: true }).waitFor();
        await page.getByLabel("Choose a file").selectOption("resources/large.txt");
        await page.getByText("This file exceeds the 64 KiB text preview limit. Download the package to inspect the complete file.", { exact: true }).waitFor();
        const app = appLink(await page.getByRole("link", { name: "Preview in OC app", exact: true }).getAttribute("href"));
        assert.equal(app.shareId, active.id);
        assert.equal(app.instanceId, context.recipientPrincipal.instanceId);
        assert.equal(app.origin, "https://private.example.test");
        const browserHref = await page.getByRole("link", { name: "Preview in this OC's browser", exact: true }).getAttribute("href");
        const target = new URL(browserHref, origin);
        assert.equal(target.pathname, `/api/home/cockpits/${context.recipientPrincipal.instanceId}/open`);
        assert.equal(target.searchParams.get("share_id"), active.id);
        assert.equal(requests.some((request) => request.method !== "GET"), false);
        assert.deepEqual(errors, []);
      } finally { await view.close(); }
    });
    await t.test("local OC target uses its immutable instance ID, not another computer's loopback address", async () => {
      context.homeRepository.update((state) => {
        state.instances = state.instances.map((instance) => instance.id === context.recipientPrincipal.instanceId
          ? { ...instance, placement: "local", cockpitPath: "/cockpit" } : instance);
      });
      const { view, page } = await open(context.recipient);
      try {
        const link = page.getByRole("link", { name: "Preview in OC app", exact: true });
        await link.waitFor();
        const app = appLink(await link.getAttribute("href"));
        assert.equal(app.instanceId, context.recipientPrincipal.instanceId);
        assert.equal(app.origin, null);
        assert.equal(await page.getByRole("link", { name: "Preview in this OC's browser", exact: true }).count(), 0);
      } finally { await view.close(); }
    });
    await t.test("authorized reader without an OC can view on a phone without an import success claim", async () => {
      const { view, page, errors } = await open(context.stranger, noOc, 390);
      try {
        await page.locator(".share-file-text").waitFor();
        await page.getByText("You can read this share without an OC.", { exact: false }).waitFor();
        assert.equal(await page.getByRole("link", { name: "Preview in OC app", exact: true }).count(), 0);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        await page.screenshot({ path: join(siteRoot, "test-results", "share-link", "phone.png"), fullPage: true });
        assert.deepEqual(errors, []);
      } finally { await view.close(); }
    });
    await t.test("changing to another authorized account fences the old page instead of mixing identities", async () => {
      const { view, page } = await open(context.recipient, both);
      try {
        await page.locator(".share-file-text").waitFor();
        await view.addCookies([{ name: "oc_home_session", value: context.stranger.token, url: origin }]);
        await page.getByLabel("Choose a file").selectOption("resources/binary.bin");
        await page.getByRole("heading", { name: "This share is unavailable" }).waitFor();
        await page.getByRole("link", { name: "Sign in again", exact: true }).waitFor();
        assert.equal(await page.locator(".share-file-text,.share-targets").count(), 0);
      } finally { await view.close(); }
    });
    await t.test("revocation hides a previously displayed snapshot after revalidation", async () => {
      const { view, page } = await open(context.recipient);
      try {
        await page.locator(".share-file-text").waitFor();
        context.service.revoke(context.senderPrincipal, { share_id: active.id });
        await page.getByRole("button", { name: "Refresh share", exact: true }).click();
        await page.getByRole("heading", { name: "This share is unavailable" }).waitFor();
        assert.equal(await page.locator(".share-file-text,.share-targets").count(), 0);
      } finally { await view.close(); }
    });
    await t.test("revoked and invalid links never render an old package or import target", async () => {
      const { view, page } = await open(context.recipient, revoked);
      try {
        await page.getByRole("heading", { name: "This share is unavailable" }).waitFor();
        await page.goto(`${origin}/share/not-a-valid-id`, { waitUntil: "networkidle" });
        await page.getByRole("heading", { name: "Invalid share link" }).waitFor();
        assert.equal(await page.locator(".share-file-text,.share-targets").count(), 0);
      } finally { await view.close(); }
    });
    await t.test("an expired link cannot show its old files or target chooser", async () => {
      const { view, page } = await open(context.recipient, expired);
      try {
        await page.getByRole("heading", { name: "This share is unavailable" }).waitFor();
        assert.equal(await page.locator(".share-file-text,.share-targets").count(), 0);
      } finally { await view.close(); }
    });
  } finally {
    await browser?.close();
    await vite?.close();
    await new Promise((resolve) => api.close(resolve));
    for (const [key, value] of Object.entries(saved)) {
      if (value === undefined) delete process.env[key]; else process.env[key] = value;
    }
    context.close();
  }
});
