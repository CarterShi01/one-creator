"use strict";

const { test, expect } = require("@playwright/test");
const { _electron: electron } = require("playwright");
const { createHash, randomBytes } = require("node:crypto");
const http = require("node:http");
const path = require("node:path");
const fs = require("node:fs");

const account = { id: "acct_browser_fixture", email: "desktop@example.test", display_name: "Desktop Person" };
const opaque = () => randomBytes(32).toString("base64url");
const digest = (value) => createHash("sha256").update(value).digest("base64url");

async function officialFixture() {
  const grants = new Map();
  const sessions = new Set();
  const privateVisits = [];
  const privateServer = http.createServer((req, res) => {
    const url = new URL(req.url, "http://localhost");
    const hasSession = (req.headers.cookie ?? "").split(";").some((part) =>
      part.trim() === "fixture_private_session=shared-partition-proof");
    privateVisits.push({
      path: req.url, hasSession, hasHomeCookie: (req.headers.cookie ?? "").includes("oc_home_session="),
    });
    if (!hasSession) { res.writeHead(401); res.end("Existing private session required"); return; }
    if (url.pathname === "/sso/callback") {
      res.writeHead(303, { location: "/cockpit", "cache-control": "no-store" });
      res.end();
      return;
    }
    if (url.pathname === "/cockpit") {
      res.writeHead(200, { "content-type": "text/html", "cache-control": "no-store" });
      res.end('<!doctype html><meta charset="utf-8"><h1>Owner private Workspace</h1>');
      return;
    }
    res.writeHead(404);
    res.end();
  });
  await new Promise((resolve) => privateServer.listen(0, "localhost", resolve));
  const privateOrigin = `http://localhost:${privateServer.address().port}`;
  let origin;
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, origin);
    const send = (status, body, headers = {}) => {
      res.writeHead(status, { "content-type": "application/json", "cache-control": "no-store", ...headers });
      res.end(JSON.stringify(body));
    };
    let text = "";
    for await (const chunk of req) text += chunk;
    const input = text ? JSON.parse(text) : {};
    if (url.pathname === "/api/native-auth/start") {
      if (req.headers.origin || input.code_challenge_method !== "S256"
          || !/^http:\/\/127\.0\.0\.1:\d+\/oc-account\/callback$/.test(input.redirect_uri)) {
        return send(400, { error: "invalid_request" });
      }
      const id = opaque();
      const cancel = opaque();
      grants.set(id, { ...input, cancel, status: "pending" });
      return send(201, {
        request_id: id, cancel_token: cancel, authorization_path: `/desktop-auth?request=${id}`,
        expires_at: new Date(Date.now() + 600000).toISOString(),
      });
    }
    if (url.pathname === "/api/native-auth/exchange") {
      const grant = [...grants.values()].find((item) => item.code === input.code);
      if (!grant || grant.status !== "approved" || input.state !== grant.state
          || input.redirect_uri !== grant.redirect_uri || digest(input.code_verifier) !== grant.code_challenge) {
        return send(400, { error: "invalid_grant" });
      }
      grant.status = "consumed";
      grant.token = `home1.${opaque()}`;
      sessions.add(grant.token);
      return send(200, { account }, {
        "set-cookie": `oc_home_session=${grant.token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=3600`,
      });
    }
    if (url.pathname === "/api/native-auth/cancel") {
      const grant = grants.get(input.request_id);
      if (!grant || grant.cancel !== input.cancel_token) return send(403, { error: "invalid_cancellation" });
      grant.status = "cancelled";
      sessions.delete(grant.token);
      return send(200, { cancelled: true });
    }
    const token = (req.headers.cookie ?? "").split(";").map((part) => part.trim())
      .find((part) => part.startsWith("oc_home_session="))?.slice("oc_home_session=".length);
    if (url.pathname === "/api/native-auth/logout") {
      sessions.delete(token);
      return send(200, { signed_out: true });
    }
    if (url.pathname === "/api/home") return send(sessions.has(token) ? 200 : 401,
      sessions.has(token) ? { account } : { error: "official_session_required" });
    if (url.pathname === "/api/home/cockpits/private-owner/open") {
      if (!sessions.has(token)) return send(401, { error: "official_session_required" });
      res.writeHead(303, { location: `${privateOrigin}/sso/callback`, "cache-control": "no-store" });
      res.end();
      return;
    }
    if (url.pathname === "/account" && sessions.has(token)) {
      res.writeHead(200, { "content-type": "text/html", "cache-control": "no-store" });
      res.end(`<!doctype html><meta charset="utf-8"><h1>OC account settings</h1><p>${account.email}</p>
        <a href="/api/home/cockpits/private-owner/open">Open Workspace</a>`);
      return;
    }
    send(404, { error: "not_found" });
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  origin = `http://127.0.0.1:${server.address().port}`;
  return {
    origin, privateOrigin, privateVisits, sessions, grants,
    approve(browserUrl) {
      const url = new URL(browserUrl);
      expect(url.origin).toBe(origin);
      expect(url.pathname).toBe("/desktop-auth");
      const grant = grants.get(url.searchParams.get("request"));
      expect(grant.status).toBe("pending");
      grant.status = "approved";
      grant.code = opaque();
      const callback = new URL(grant.redirect_uri);
      callback.searchParams.set("code", grant.code);
      callback.searchParams.set("state", grant.state);
      return callback;
    },
    async close() {
      server.closeAllConnections();
      privateServer.closeAllConnections();
      await new Promise((resolve) => server.close(resolve));
      await new Promise((resolve) => privateServer.close(resolve));
    },
  };
}

async function launch(state, officialOrigin) {
  const env = {
    ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: state,
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"),
    OC_DESKTOP_FIXTURE_OFFICIAL_ORIGIN: officialOrigin,
  };
  if (!officialOrigin) delete env.OC_DESKTOP_FIXTURE_OFFICIAL_ORIGIN;
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  await app.evaluate(({ shell }) => {
    globalThis.accountOpenedUrls = [];
    shell.openExternal = async (url) => { globalThis.accountOpenedUrls.push(url); };
  });
  const page = await app.firstWindow();
  await expect(page.locator("#account-open")).toBeVisible();
  return { app, page };
}

test("the product account can start before Docker, release metadata or a Brain exists", async ({}, info) => {
  const official = await officialFixture();
  let app;
  try {
    const launched = await launch(info.outputPath("fresh-account-profile"));
    app = launched.app;
    await app.evaluate((_electron, { fixtureOrigin, productOrigin }) => {
      const actualFetch = globalThis.fetch;
      globalThis.fetch = (input, options) => {
        const url = new URL(input);
        return actualFetch(url.origin === productOrigin
          ? `${fixtureOrigin}${url.pathname}${url.search}` : input, options);
      };
    }, { fixtureOrigin: official.origin, productOrigin: require("../package.json").ocOfficialHome });
    await expect(launched.page.locator("#phase")).toHaveText("尚未连接");
    await launched.page.locator("#account-open").click();
    await expect.poll(() => app.evaluate(() => globalThis.accountOpenedUrls.length)).toBe(1);
    const browser = new URL(await app.evaluate(() => globalThis.accountOpenedUrls[0]));
    expect(browser.origin).toBe(require("../package.json").ocOfficialHome);
    expect(browser.pathname).toBe("/desktop-auth");
    expect(official.grants.size).toBe(1);
    const state = await launched.page.evaluate(() => window.oc.invoke("status"));
    expect(state.mode).toBe(null);
    expect(state.history.some((action) => ["create", "join", "connect-agent", "enable-execution"].includes(action))).toBe(false);
    await launched.page.locator("#account-cancel").click();
    await expect.poll(() => [...official.grants.values()][0].status).toBe("cancelled");
    expect(official.sessions.size).toBe(0);
  } finally {
    if (app) await app.close();
    await official.close();
  }
});

test("an account app-link waits for initial runtime inspection without a busy-operation dialog", async ({}, info) => {
  const official = await officialFixture();
  const previous = process.env.OC_DESKTOP_FIXTURE_DELAY_STATUS;
  process.env.OC_DESKTOP_FIXTURE_DELAY_STATUS = "1";
  let app;
  try {
    const launched = await launch(info.outputPath("app-link-account-profile"), official.origin);
    app = launched.app;
    await app.evaluate(({ app: application, dialog }) => {
      globalThis.accountLinkErrors = [];
      dialog.showErrorBox = (_title, detail) => globalThis.accountLinkErrors.push(detail);
      application.emit("second-instance", {}, ["contextoctopus://account"]);
    });
    await expect.poll(() => app.evaluate(() => globalThis.accountOpenedUrls.length)).toBe(1);
    expect(await app.evaluate(() => globalThis.accountLinkErrors)).toEqual([]);
    await launched.page.locator("#account-cancel").click();
    await expect.poll(() => [...official.grants.values()][0].status).toBe("cancelled");
  } finally {
    if (app) await app.close();
    await official.close();
    if (previous === undefined) delete process.env.OC_DESKTOP_FIXTURE_DELAY_STATUS;
    else process.env.OC_DESKTOP_FIXTURE_DELAY_STATUS = previous;
  }
});

test("system-browser approval returns to the same Electron account with an HttpOnly session and no renderer token", async ({}, info) => {
  const official = await officialFixture();
  let app;
  try {
    const launched = await launch(info.outputPath("account-profile"), official.origin);
    app = launched.app;
    const page = launched.page;
    await page.locator("#account-open").click();
    await expect(page.locator("#account-state")).toContainText("系统浏览器");
    await expect.poll(() => app.evaluate(() => globalThis.accountOpenedUrls.length)).toBe(1);
    const [opened] = await app.evaluate(() => globalThis.accountOpenedUrls);
    const waiting = await page.evaluate(() => window.oc.account("status"));
    expect(waiting).toEqual({ phase: "waiting", account: null, error: null });
    expect(official.sessions.size).toBe(0);
    const callback = official.approve(opened);
    const wrongState = new URL(callback);
    wrongState.searchParams.set("state", "x".repeat(43));
    expect((await fetch(wrongState)).status).toBe(400);
    expect(await page.evaluate(() => window.oc.account("status"))).toEqual(waiting);
    const completion = await fetch(callback);
    expect(completion.status).toBe(200);
    expect(await completion.text()).toContain("Return to the application");
    await expect.poll(() => app.context().pages().filter((candidate) => candidate.url().startsWith(official.origin)).length).toBe(1);
    const accountPage = app.context().pages().find((candidate) => candidate.url().startsWith(official.origin));
    await expect(accountPage.getByRole("heading", { name: "OC account settings" })).toBeVisible();
    await expect(accountPage).toHaveURL(`${official.origin}/account?surface=desktop`);
    await expect(page.locator("#account-name")).toHaveText(account.display_name);
    const state = await page.evaluate(() => window.oc.account("status"));
    expect(state).toEqual({ phase: "signed_in", account, error: null });
    expect(await accountPage.evaluate(() => ({
      native: typeof window.oc, node: typeof window.require, cookie: document.cookie,
      local: JSON.stringify(localStorage), session: JSON.stringify(sessionStorage),
    }))).toEqual({ native: "undefined", node: "undefined", cookie: "", local: "{}", session: "{}" });
    const cookieMetadata = await app.evaluate(async ({ session }, origin) => {
      const cookies = await session.fromPartition("persist:oc-workspace").cookies.get({
        url: `${origin}/`, name: "oc_home_session",
      });
      return cookies.map(({ name, httpOnly, hostOnly, path, sameSite }) => ({ name, httpOnly, hostOnly, path, sameSite }));
    }, official.origin);
    expect(cookieMetadata).toEqual([{ name: "oc_home_session", httpOnly: true, hostOnly: true, path: "/", sameSite: "strict" }]);
    const accountViewId = await app.evaluate(({ webContents }, url) =>
      webContents.getAllWebContents().find((item) => item.getURL() === url).id, accountPage.url());
    await app.evaluate(async ({ session }, origin) => {
      await session.fromPartition("persist:oc-workspace").cookies.set({
        url: `${origin}/`, name: "fixture_private_session", value: "shared-partition-proof",
        path: "/", httpOnly: true, sameSite: "lax",
      });
    }, official.privateOrigin);
    await accountPage.getByRole("link", { name: "Open Workspace", exact: true }).click();
    await expect(accountPage).toHaveURL(`${official.privateOrigin}/cockpit?surface=desktop`);
    await expect(accountPage.getByRole("heading", { name: "Owner private Workspace" })).toBeVisible();
    expect(await app.evaluate(({ BrowserWindow, session, webContents }, id) => {
      const current = webContents.fromId(id);
      return { sameSession: current.session === session.fromPartition("persist:oc-workspace"),
        windows: BrowserWindow.getAllWindows().length };
    }, accountViewId)).toEqual({ sameSession: true, windows: 1 });
    expect(await accountPage.evaluate(() => ({
      native: typeof window.oc, node: typeof window.require, cookie: document.cookie,
    }))).toEqual({ native: "undefined", node: "undefined", cookie: "" });
    expect(official.privateVisits.filter((visit) => ["/sso/callback", "/cockpit"]
      .includes(new URL(visit.path, official.privateOrigin).pathname)))
      .toEqual([
        { path: "/sso/callback", hasSession: true, hasHomeCookie: false },
        { path: "/cockpit?surface=desktop", hasSession: true, hasHomeCookie: false },
      ]);
    expect(await app.evaluate(() => globalThis.accountOpenedUrls)).toEqual([opened]);
    await app.evaluate(({ Menu }) =>
      Menu.getApplicationMenu().items[0].submenu.items.find((item) => item.label === "账户与设置").click());
    await expect(accountPage).toHaveURL(`${official.origin}/account?surface=desktop`);
    await expect(accountPage.getByRole("heading", { name: "OC account settings" })).toBeVisible();
    expect(await app.evaluate(({ webContents }, id) => webContents.fromId(id).getURL(),
      accountViewId)).toBe(`${official.origin}/account?surface=desktop`);
    const visibleContext = await page.evaluate(() => ({
      text: document.body.innerText,
      local: JSON.stringify(localStorage), session: JSON.stringify(sessionStorage),
    }));
    const secretContext = JSON.stringify({ state, visibleContext, opened, accountUrl: accountPage.url() });
    for (const grant of official.grants.values()) {
      for (const secret of [grant.token, grant.code, grant.state, grant.cancel]) expect(secretContext).not.toContain(secret);
    }
    expect(secretContext).not.toContain("code_verifier");
    const runtimeState = fs.readFileSync(path.join(info.outputPath("account-profile"), "connection", "fixture.json"), "utf8");
    expect(JSON.parse(runtimeState).mode).toBeNull();
    expect(runtimeState).not.toContain("home1.");
    await app.evaluate(({ Menu }) => Menu.getApplicationMenu().items[0].submenu.items[0].click());
    page.once("dialog", (dialog) => dialog.accept());
    await page.locator("#account-logout").click();
    await expect(page.locator("#account-logout")).toBeHidden();
    expect(await page.evaluate(() => window.oc.account("status"))).toEqual({ phase: "signed_out", account: null, error: null });
    expect(official.sessions.size).toBe(0);
  } finally {
    if (app) await app.close();
    await official.close();
  }
});

test("native cancellation closes the pending request without signing in or changing the connection", async ({}, info) => {
  const official = await officialFixture();
  let app;
  try {
    const launched = await launch(info.outputPath("cancel-profile"), official.origin);
    app = launched.app;
    const page = launched.page;
    await page.locator("#account-open").click();
    await expect.poll(() => app.evaluate(() => globalThis.accountOpenedUrls.length)).toBe(1);
    await expect(page.locator("#account-cancel")).toBeVisible();
    await page.locator("#account-cancel").click();
    await expect(page.locator("#account-cancel")).toBeHidden();
    expect(await page.evaluate(() => window.oc.account("status"))).toEqual({ phase: "signed_out", account: null, error: null });
    expect([...official.grants.values()].map((grant) => grant.status)).toEqual(["cancelled"]);
    expect(official.sessions.size).toBe(0);
    await expect(page.locator("#phase")).toHaveText("尚未连接");
  } finally {
    if (app) await app.close();
    await official.close();
  }
});
