"use strict";
const { test, expect } = require("@playwright/test");
const { _electron: electron } = require("playwright");
const path = require("node:path");
const http = require("node:http");
const fs = require("node:fs");

const APP_ORIGIN = "oc-app://workspace";

async function launch(state, extra = {}) {
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: state,
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"), ...extra };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  const page = await app.firstWindow();
  await expect(page.locator("#phase")).toHaveText("尚未开始");
  return { app, page };
}

async function openManagement(page) {
  const details = page.locator("details", { has: page.locator("summary", { hasText: "管理" }) });
  if (!(await details.evaluate((node) => node.open))) await details.locator("summary").first().click();
}

/** A minimal OC server: server facts, the desktop login endpoints and a session probe. */
function fakeServer() {
  const token = "oc_app_session_fixture";
  const server = http.createServer(async (request, response) => {
    const url = new URL(request.url, "http://127.0.0.1");
    const json = (status, body) => { response.writeHead(status, { "content-type": "application/json" }); response.end(JSON.stringify(body)); };
    if (url.pathname === "/v1/server-info") return json(200, { schema: "oc.server-info/1", api_contract: 1, product_version: "fixture" });
    if (url.pathname === "/v1/auth/client/start") {
      const target = new URL(url.searchParams.get("redirect_uri"));
      target.searchParams.set("code", "fixture-code");
      target.searchParams.set("state", url.searchParams.get("state"));
      server.lastStart = url;
      response.writeHead(303, { location: target.href });
      return response.end();
    }
    if (url.pathname === "/v1/auth/client/exchange") {
      let body = "";
      for await (const chunk of request) body += chunk;
      server.exchange = JSON.parse(body);
      return json(200, { ok: true, token, label: "oc-fixture", account_id: "alice" });
    }
    if (url.pathname === "/v1/auth/client/revoke") { server.revoked = request.headers.authorization; return json(200, { ok: true }); }
    if (url.pathname === "/v1/me") {
      const authed = request.headers.authorization === `Bearer ${token}`;
      server.cookies = (server.cookies ?? 0) + (request.headers.cookie ? 1 : 0);
      return json(200, { login_required: true, authed, user: authed ? "alice" : null, bypass: false, login_url: null,
        principal: authed ? { kind: "founder", id: "alice", identity: null, permissions: [], permission_revision: 1, access_revision: 0 } : null });
    }
    return json(404, { error: "not_found" });
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve({ server, token, origin: `http://127.0.0.1:${server.address().port}` })));
}

test("the interface is bundled: the window loads the app protocol with native chrome", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("native-chrome"));
  try {
    expect(page.url().startsWith(`${APP_ORIGIN}/connect`)).toBe(true);
    const chrome = await app.evaluate(({ Menu, BrowserWindow }) => {
      const menu = Menu.getApplicationMenu();
      const window = BrowserWindow.getAllWindows()[0];
      globalThis.nativeMenuRequests = [];
      menu.popup = (options) => globalThis.nativeMenuRequests.push(options.window.id);
      return { labels: menu.items.map((item) => item.label), autoHide: window.isMenuBarAutoHide(),
        platform: process.platform, id: window.id, windows: BrowserWindow.getAllWindows().length,
        views: window.contentView.children.length };
    });
    expect(chrome.labels).toEqual(["OC", "编辑", "工作面"]);
    expect(chrome.windows).toBe(1);
    expect(chrome.views).toBe(0);
    if (chrome.platform === "win32") expect(chrome.autoHide).toBe(true);
    await page.getByRole("button", { name: "应用菜单", exact: true }).click();
    expect(await app.evaluate(() => globalThis.nativeMenuRequests)).toEqual([chrome.id]);
    expect(await page.evaluate(() => window.oc.platform)).toBe(chrome.platform);
    const header = await page.locator("[data-connection-header]").boundingBox();
    expect(header.height).toBe(48);
    // The page has no Node and cannot reach arbitrary URLs through the data proxy.
    expect(await page.evaluate(() => typeof require)).toBe("undefined");
    for (const bad of ["/api/me", "https://evil.example/v1/me", "/v1/../admin"]) {
      expect(await page.evaluate(async (path) => {
        try { await window.oc.api.request({ path }); return false; } catch { return true; }
      }, bad)).toBe(true);
    }
  } finally { await app.close(); }
});

test("a joined client signs this device in through the server and enters the bundled Workspace", async ({}, info) => {
  const { server, token, origin } = await fakeServer();
  let app;
  try {
    const loaded = await launch(info.outputPath("viewer"));
    app = loaded.app;
    const page = loaded.page;
    // The system browser is replaced by a plain HTTP client. Follow the one
    // expected redirect explicitly: Electron's browser-process fetch does not
    // consistently follow a redirect from the fixture OC to the loopback
    // callback on every CI platform.
    await app.evaluate(({ shell }) => {
      shell.openExternal = async (url) => {
        const started = await fetch(url, { redirect: "manual" });
        if (started.status !== 303) throw new Error(`unexpected auth start status: ${started.status}`);
        const callback = started.headers.get("location");
        if (!callback) throw new Error("auth start did not return a callback");
        const finished = await fetch(callback, { redirect: "manual" });
        if (!finished.ok) throw new Error(`unexpected auth callback status: ${finished.status}`);
      };
    });
    await page.locator("#choose-join").click();
    await page.locator("#endpoint").fill(origin);
    await page.getByRole("button", { name: "连接", exact: true }).click();
    await expect(page.locator("#phase")).toHaveText("运行中");
    await expect(page.locator("#role-label")).toHaveText("已连接其他电脑上的 OC");
    await expect(page.locator("#agent-prompt")).toContainText(`claude mcp add --transport http oc ${origin}/mcp`);
    await page.locator("#agent-other").click();
    await expect(page.locator("#agent-prompt")).toContainText(`${origin}/setup`);
    await expect(page.locator("#enter-workspace")).toBeDisabled();
    const state = await page.evaluate(() => window.oc.server.invoke("status"));
    expect(state.viewerOnly).toBe(true);
    for (const action of ["join", "connect-agent"]) {
      expect(await page.evaluate(async (action) => {
        try { await window.oc.server.invoke(action, { confirmed: true, agent: "codex" }); return false; } catch { return true; }
      }, action)).toBe(true);
    }

    await page.locator("#sign-in").click();
    await expect.poll(() => page.evaluate(() => window.oc.auth.status()), { timeout: 15_000 })
      .toMatchObject({ phase: "signed_in", origin });
    await expect(page.locator("#enter-workspace")).toBeEnabled();
    expect(server.lastStart.searchParams.get("code_challenge_method")).toBe("S256");
    expect(new URL(server.lastStart.searchParams.get("redirect_uri")).hostname).toBe("127.0.0.1");
    expect(server.exchange.code).toBe("fixture-code");
    expect(await page.evaluate(() => window.oc.auth.status())).toMatchObject({ phase: "signed_in", origin });

    // Data requests carry the device credential added by the main process; the page never sees it.
    const probe = await page.evaluate(() => window.oc.api.request({ path: "/v1/me" }));
    expect(JSON.parse(probe.body)).toMatchObject({ authed: true, user: "alice" });
    expect(JSON.stringify(probe)).not.toContain(token);
    expect(server.cookies ?? 0).toBe(0);

    await page.locator("#enter-workspace").click();
    await expect(page).toHaveURL(`${APP_ORIGIN}/cockpit`);
    await expect(page.locator('[data-workspace-shell="desktop"]')).toBeVisible();
    await page.screenshot({ path: info.outputPath("bundled-workspace.png") });

    await page.goto(`${APP_ORIGIN}/connect`);
    await openManagement(page);
    page.once("dialog", (dialog) => dialog.accept());
    await page.getByRole("button", { name: "退出登录", exact: true }).click();
    await expect(page.locator("#sign-in")).toBeVisible();
    expect(server.revoked).toBe(`Bearer ${token}`);
    await openManagement(page);
    page.once("dialog", (dialog) => dialog.accept());
    await page.locator("#disconnect").click();
    await expect(page.locator("#phase")).toHaveText("尚未开始");
  } finally {
    if (app) await app.close();
    await new Promise((resolve) => server.close(resolve));
  }
});

test("one click starts OC on this computer; a failed start is explained and changes nothing", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("create-failure"));
  try {
    // There is no choice, form, release, model or key to fill in.
    await expect(page.locator("#choose-create, #create-consent, #indexing-config, #index-key")).toHaveCount(0);
    await expect(page.locator("#create-submit")).toHaveText("开始使用");
    await page.locator("#create-submit").click();
    await expect(page.locator("#feedback")).toContainText("未建立本地主脑");
    await expect(page.locator("#feedback")).toHaveAttribute("data-error", "true");
    await expect(page.locator("#phase")).toHaveText("尚未开始");
  } finally { await app.close(); }
});

test("only a local OC continues first-owner setup; there is no Agent connection control", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("owner"), { OC_DESKTOP_FIXTURE_OWNER_REQUIRED: "1" });
  try {
    await page.locator("#create-submit").click();
    await expect(page.locator("#phase")).toHaveText("待确认身份");
    await expect(page.locator("#role-label")).toHaveText("在这台电脑上运行");
    await expect(page.locator("#authorization-step")).toBeVisible();
    await expect(page.locator("#sign-in")).toBeDisabled();
    await expect(page.locator("#connect-agent")).toHaveCount(0);
    await page.locator("#owner-continue").click();
    await expect(page.locator("#phase")).toHaveText("运行中");
  } finally { await app.close(); }
});

test("a retained local OC resumes automatically after an installer replacement stopped its process tree", async ({}, info) => {
  const state = info.outputPath("resume-after-upgrade");
  const connection = path.join(state, "connection");
  fs.mkdirSync(connection, { recursive: true });
  fs.writeFileSync(path.join(connection, "fixture.json"), JSON.stringify({
    mode: "create", endpoint: "http://127.0.0.1:8787", phase: "offline",
    local: { installed: true, ready: false }, history: [],
  }));
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: state,
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs") };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  try {
    const page = await app.firstWindow();
    await expect(page.locator("#phase")).toHaveText("运行中");
    const saved = JSON.parse(fs.readFileSync(path.join(connection, "fixture.json"), "utf8"));
    expect(saved.history.slice(0, 2)).toEqual(["status", "start"]);
  } finally { await app.close(); }
});

test("a failed computer check is explained in plain words before anything is created", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("doctor"), { OC_DESKTOP_FIXTURE_DOCTOR_FAIL: "1" });
  try {
    await page.locator("#create-submit").click();
    await expect(page.locator("#feedback")).toContainText("磁盘剩余空间不足");
    await expect(page.locator("#phase")).toHaveText("尚未开始");
    expect(await page.evaluate(() => window.oc.server.invoke("status"))).toMatchObject({ mode: null });
  } finally { await app.close(); }
});

test("an unknown backend is visible and does not create another primary", async ({}, info) => {
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: info.outputPath("broken"),
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"), OC_DESKTOP_FIXTURE_STATUS_FAIL: "1" };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  try {
    const page = await app.firstWindow();
    await expect(page.locator("#feedback")).toHaveAttribute("data-error", "true");
    await expect(page.locator("#enter-workspace")).toHaveCount(0);
  } finally { await app.close(); }
});

test("connect links only pre-fill the connection form", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("connect-link"));
  try {
    await app.evaluate(({ app: electronApp }) => electronApp.emit("open-url", { preventDefault() {} },
      "contextoctopus://connect?origin=https%3A%2F%2Foc.example.com"));
    await expect(page.locator("#endpoint")).toHaveValue("https://oc.example.com");
    // The deep link may arrive while the initial status read is still in
    // flight. Wait for that read instead of racing the host's operation lock.
    await expect.poll(() => page.evaluate(async () => {
      try { return (await window.oc.server.invoke("status")).mode; }
      catch { return "busy"; }
    })).toBe(null);
  } finally { await app.close(); }
});

test("real Python viewer does not require WSL, Docker or Agent authorization", async ({}, info) => {
  const server = http.createServer((request, response) => {
    response.setHeader("content-type", "application/json");
    response.end(JSON.stringify({ ok: true, service: "oc-app" }));
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: info.outputPath("python-viewer") };
  delete env.OC_DESKTOP_TEST_RUNTIME;
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  try {
    const page = await app.firstWindow();
    await expect(page.locator("#phase")).toHaveText("尚未开始");
    await page.locator("#choose-join").click();
    await page.locator("#endpoint").fill(`http://127.0.0.1:${server.address().port}`);
    await page.getByRole("button", { name: "连接", exact: true }).click();
    await expect(page.locator("#phase")).toHaveText("运行中");
    expect(await page.evaluate(() => window.oc.server.invoke("status"))).toMatchObject({ viewerOnly: true, agents: [] });
  } finally { await app.close(); await new Promise((resolve) => server.close(resolve)); }
});
