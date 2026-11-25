"use strict";
const { test, expect } = require("@playwright/test");
const { _electron: electron } = require("playwright");
const path = require("node:path");
const http = require("node:http");
const fs = require("node:fs");

const APP_ORIGIN = "oc-app://workspace";
const AGENT_CONNECT = `${APP_ORIGIN}/cockpit?v=agent&agent_view=connect`;

function setupContract(origin) {
  const endpoint = `${origin}/mcp`;
  return {
    schema_version: "oc.agent-setup/4", product: "ContextOctopus", oc_origin: origin,
    setup_url: `${origin}/setup`, contract_url: `${origin}/api/setup`,
    direct_mcp: {
      schema: "oc.direct-mcp-setup/1", endpoint, transport: "streamable-http",
      authorization: "oauth-authorization-code-pkce", browser_confirmation: true,
      clients: [
        { id: "claude", label: "Claude Code", connection_name: "oc",
          add_command: `claude mcp add --transport http oc ${endpoint}`, login_command: "",
          lines: [`claude mcp add --transport http oc ${endpoint}`], then: "然后在 Claude Code 里输入 /mcp，在浏览器里同意一次。" },
        { id: "codex", label: "Codex", connection_name: "oc",
          add_command: `codex mcp add oc --url ${endpoint}`, login_command: "codex mcp login oc",
          lines: [`codex mcp add oc --url ${endpoint}`, "codex mcp login oc"], then: "第二行会打开浏览器，在里面同意一次。" },
      ],
      instruction: `请把 ${endpoint} 添加为名为 oc 的 MCP 服务，并发起 MCP 登录。完整说明在 ${origin}/setup 。`,
    },
    agents: [{ name: "claude", label: "Claude Code", mcp: "supported" }, { name: "codex", label: "Codex", mcp: "supported" }],
    consent: { mcp: { required: true, scope: "当前机器和当前 Agent 的 MCP 访问" } }, limitations: [],
  };
}

async function launchElectron(env) {
  const app = await electron.launch({
    ...(process.env.OC_DESKTOP_ELECTRON_PATH ? { executablePath: process.env.OC_DESKTOP_ELECTRON_PATH } : {}),
    args: [path.resolve(__dirname, ".."), "--disable-gpu"], env,
  });
  await app.evaluate(({ shell }) => {
    globalThis.openedExternal = [];
    shell.openExternal = async (url) => { globalThis.openedExternal.push(url); };
  });
  return app;
}

async function launch(state, extra = {}) {
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: state,
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"), ...extra };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await launchElectron(env);
  const page = await app.firstWindow();
  await expect(page.locator("#phase")).toHaveText("尚未开始");
  return { app, page };
}

/**
 * First run begins with the real choice. No page asks the person to "sign in
 * first", nothing is opened in the browser before they act, and no stored flag
 * from an older release can skip anything.
 */
async function firstScreen(app, page) {
  await expect(page.locator("#create-submit")).toBeVisible();
  await expect(page.locator("#choose-join")).toBeVisible();
  await expect(page.locator("#official-sign-in, #sign-in-continue")).toHaveCount(0);
  expect(await app.evaluate(() => globalThis.openedExternal)).toEqual([]);
}

test("overlapping startup checks share one status read without an internal IPC banner", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("overlapping-startup-status"), {
    OC_DESKTOP_FIXTURE_DELAY_STATUS: "1",
  });
  try {
    await firstScreen(app, page);
    await expect(page.locator("#feedback")).toHaveCount(0);
    await expect(page.locator("body")).not.toContainText("oc:invoke");
    const saved = JSON.parse(fs.readFileSync(
      path.join(info.outputPath("overlapping-startup-status"), "connection", "fixture.json"), "utf8",
    ));
    expect(saved.history.filter((action) => action === "status")).toHaveLength(1);
  } finally { await app.close(); }
});

/** 连接我的 OC › 输入一个 OC 地址. */
async function joinByAddress(page, origin) {
  await page.locator("#choose-join").click();
  await page.locator("#join-address > summary").click();
  await page.locator("#endpoint").fill(origin);
  await page.getByRole("button", { name: "连接", exact: true }).click();
}

/** A minimal OC server: server facts, the desktop login endpoints and a session probe. */
function fakeServer() {
  const token = "oc_app_session_fixture";
  const hostingToken = "oc_bootstrap_electron-hosting-code-0001";
  const server = http.createServer(async (request, response) => {
    const url = new URL(request.url, "http://127.0.0.1");
    const json = (status, body) => { response.writeHead(status, { "content-type": "application/json" }); response.end(JSON.stringify(body)); };
    if (url.pathname === "/v1/server-info") return json(200, { schema: "oc.server-info/1", api_contract: 1, product_version: "fixture" });
    if (url.pathname === "/v1/distribution/setup") return json(200, setupContract(`http://${request.headers.host}`));
    if (url.pathname === "/v1/account/hands") return json(200, { hands: [] });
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
    if (url.pathname === "/v1/account/hosting/registrations" && request.method === "POST") {
      server.registrations = (server.registrations ?? 0) + 1;
      server.registrationAuthorization = request.headers.authorization;
      return json(201, { ok: true, token: hostingToken });
    }
    if (url.pathname === "/v1/work/dispatch" && request.method === "GET") {
      return json(200, {
        paused: false,
        control: { scope: "tenant", paused: false, revision: 1, note: null, updated_by: null, updated_at: null },
        projects: [{ project: "demo", paused: false, accepting: true, waiting: 0, oldest_waiting_task: null }],
        held: [], agents: [], machines: [],
        settings: { lease_seconds: 900, report_every_seconds: 300, unclaimed_after_seconds: 3600 },
        observed_at: "2026-11-21T00:00:00Z",
      });
    }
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

async function completeBrowserDeviceAuth(app) {
  await app.evaluate(({ shell }) => {
    shell.openExternal = async (url) => {
      if (new URL(url).pathname === "/account") { globalThis.openedExternal.push(url); return; }
      const started = await fetch(url, { redirect: "manual" });
      if (started.status !== 303) throw new Error(`unexpected auth start status: ${started.status}`);
      const callback = started.headers.get("location");
      if (!callback) throw new Error("auth start did not return a callback");
      const finished = await fetch(callback, { redirect: "manual" });
      if (!finished.ok) throw new Error(`unexpected auth callback status: ${finished.status}`);
    };
  });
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
    expect(chrome.labels).toEqual(["OC", "编辑", "工作面", "窗口", "帮助"]);
    expect(chrome.windows).toBe(1);
    expect(chrome.views).toBe(0);
    if (chrome.platform === "win32") expect(chrome.autoHide).toBe(true);
    // Exercise one native host command, not only menu construction. This pins
    // the callback against accidentally shadowing the command wrapper in the
    // main process (which otherwise appears only as a native JavaScript error).
    await app.evaluate(({ Menu }) => {
      const edit = Menu.getApplicationMenu().items.find((item) => item.label === "编辑");
      const selectAll = edit?.submenu?.items.find((item) => item.label === "全选");
      if (!selectAll) throw new Error("native select-all command is missing");
      selectAll.click();
    });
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
    await firstScreen(app, page);
    // The system browser is replaced by a plain HTTP client. Follow the one
    // expected redirect explicitly: Electron's browser-process fetch does not
    // consistently follow a redirect from the fixture OC to the loopback
    // callback on every CI platform.
    await completeBrowserDeviceAuth(app);
    // The first screen has one primary local path; joining a server stays the secondary action.
    await expect(page.locator(".oc-connection__ripple")).toHaveCount(1);
    await expect(page.locator("#endpoint, #agent-prompt, #enter-workspace")).toHaveCount(0);
    await joinByAddress(page, origin);
    // Having chosen, device authorization opens by itself and onboarding ends
    // in the Workspace's single Agent connection surface.
    await expect(page).toHaveURL(AGENT_CONNECT, { timeout: 20_000 });
    await expect(page.locator('[data-workspace-shell="desktop"]')).toBeVisible();
    await expect(page.getByRole("heading", { name: "接入新 Agent", exact: true })).toBeVisible();
    expect(server.lastStart.searchParams.get("code_challenge_method")).toBe("S256");
    await expect(page.locator('[data-agent="claude"] code')).toHaveText(`claude mcp add --transport http oc ${origin}/mcp`);
    await expect(page.locator('[data-agent="codex"] code')).toContainText(`codex mcp add oc --url ${origin}/mcp`);
    await expect(page.locator('[data-agent="other"] code')).toContainText(`${origin}/setup`);
    const state = await page.evaluate(() => window.oc.server.invoke("status"));
    expect(state.viewerOnly).toBe(true);
    for (const action of ["join", "connect-agent"]) {
      expect(await page.evaluate(async (action) => {
        try { await window.oc.server.invoke(action, { confirmed: true, agent: "codex" }); return false; } catch { return true; }
      }, action)).toBe(true);
    }

    expect(new URL(server.lastStart.searchParams.get("redirect_uri")).hostname).toBe("127.0.0.1");
    expect(server.exchange.code).toBe("fixture-code");
    expect(await page.evaluate(() => window.oc.auth.status())).toMatchObject({ phase: "signed_in", origin });

    // Data requests carry the device credential added by the main process; the page never sees it.
    const probe = await page.evaluate(() => window.oc.api.request({ path: "/v1/me" }));
    expect(JSON.parse(probe.body)).toMatchObject({ authed: true, user: "alice" });
    expect(JSON.stringify(probe)).not.toContain(token);
    expect(server.cookies ?? 0).toBe(0);

    // A person without an Agent at hand is not stuck: this is an ordinary
    // Workspace action and “完成” returns to the Agent collection.
    await page.getByRole("button", { name: "完成", exact: true }).click();
    await expect(page).toHaveURL(`${APP_ORIGIN}/cockpit?v=agent`);
    await expect(page.locator("[data-desktop-header] [data-desktop-account]")).toBeVisible();
    await page.screenshot({ path: info.outputPath("bundled-workspace.png") });

    // Afterwards /connect is only a compatibility entry and routes to the
    // Workspace's connection status surface.
    await page.goto(`${APP_ORIGIN}/connect`);
    await expect(page).toHaveURL(`${APP_ORIGIN}/cockpit?v=connection`);
    await expect(page.getByRole("article", { name: "连接" })).toContainText("已授权");
    await page.getByRole("button", { name: "在这台电脑上退出登录", exact: true }).click();
    await page.getByRole("alertdialog", { name: "在这台电脑上退出登录？" }).getByRole("button", { name: "退出登录", exact: true }).click();
    await expect.poll(() => server.revoked).toBe(`Bearer ${token}`);
    // Signing out correctly leaves the protected Workspace. The compatibility
    // connection screen still lets the person forget this host completely.
    await expect(page).toHaveURL(`${APP_ORIGIN}/connect`);
    await expect(page.locator("#sign-in")).toBeVisible();
    await page.locator("#management > summary").click();
    await page.locator("#disconnect").click();
    await page.getByRole("alertdialog", { name: "断开这台电脑与这个 OC 的连接？" })
      .getByRole("button", { name: "断开", exact: true }).click();
    await expect(page.locator("#phase")).toHaveText("尚未开始");
  } finally {
    if (app) await app.close();
    await new Promise((resolve) => server.close(resolve));
  }
});

test("the Electron host turns Agent hosting on and off through its sealed bridge", async ({}, info) => {
  const { server, token, origin } = await fakeServer();
  let app;
  try {
    const loaded = await launch(info.outputPath("hosting"), {
      OC_DESKTOP_HOSTING_COMMAND: JSON.stringify({
        file: process.execPath, args: [path.join(__dirname, "hosting-fixture.cjs")],
      }),
    });
    app = loaded.app;
    const page = loaded.page;
    await completeBrowserDeviceAuth(app);
    await joinByAddress(page, origin);
    await expect(page).toHaveURL(AGENT_CONNECT, { timeout: 20_000 });

    const projectFolder = info.outputPath("hosted-project");
    fs.mkdirSync(projectFolder, { recursive: true });
    await app.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, projectFolder);

    const enableHosting = async () => {
      await page.locator("#hosting-enable").click();
      await expect(page.getByRole("heading", { name: "① 这台电脑上的 Agent" })).toBeVisible();
      await expect(page.locator('.oc-hosting__agents li[data-state="ready"]')).toContainText("Claude Code");
      if (await page.locator("#hosting-project").count()) {
        await page.locator("#hosting-project").selectOption("demo");
        await page.locator("#hosting-add-project").click();
        await expect(page.locator(".oc-hosting__projects")).toContainText("demo");
      }
      await page.getByRole("button", { name: "完成，开始托管", exact: true }).click();
      await expect(page.locator("#hosting-phase")).toHaveText("托管中", { timeout: 10_000 });
    };

    await page.goto(`${APP_ORIGIN}/cockpit?v=automation&automation_view=running`);
    await expect(page.locator("#hosting-phase")).toHaveText("未开启");
    await enableHosting();
    expect(server.registrations).toBe(1);
    expect(server.registrationAuthorization).toBe(`Bearer ${token}`);

    await page.locator("#hosting-disable").click();
    await expect(page.locator("#hosting-phase")).toHaveText("未开启");
    await enableHosting();
    expect(server.registrations).toBe(1);
    await page.locator("#hosting-disable").click();
    await expect(page.locator("#hosting-phase")).toHaveText("未开启");
  } finally {
    if (app) await app.close();
    await new Promise((resolve) => server.close(resolve));
  }
});

test("one click starts OC on this computer; a failed start is explained and changes nothing", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("create-failure"));
  try {
    await firstScreen(app, page);
    // There is no form, release, model or key to fill in.
    await expect(page.locator("#choose-create, #create-consent, #indexing-config, #index-key")).toHaveCount(0);
    await expect(page.locator("#create-submit")).toContainText("在这台电脑上开始");
    await expect(page.locator("#choose-join")).toContainText("连接它");
    await page.locator("#create-submit").click();
    await expect(page.locator("#feedback")).toContainText("未建立本地主脑");
    await expect(page.locator("#feedback")).toHaveAttribute("data-error", "true");
    await expect(page.locator("#phase")).toHaveText("尚未开始");
  } finally { await app.close(); }
});

test("only a local OC continues first-owner setup; there is no Agent connection control", async ({}, info) => {
  const { server, origin } = await fakeServer();
  let app;
  try {
    const loaded = await launch(info.outputPath("owner"), {
      OC_DESKTOP_FIXTURE_OWNER_REQUIRED: "1", OC_DESKTOP_FIXTURE_ENDPOINT: origin,
    });
    app = loaded.app;
    const page = loaded.page;
    await firstScreen(app, page);
    await page.locator("#create-submit").click();
    // The claim page opens by itself, from the address this OC reported, with
    // no "open this page?" question and no button to declare it done.
    await expect.poll(() => app.evaluate(() => globalThis.openedExternal)).toContain("https://home.example/console#claim=2222-3333");
    await expect(page.locator(".oc-connection__main")).not.toContainText("我已确认");
    // Once the OC reports the claim accepted, the screen continues without a click.
    await expect(page.locator("#phase")).toHaveText("运行中");
    await expect(page.locator("#role-label")).toHaveText("在这台电脑上运行");
    await expect(page.locator("#authorization-step")).toHaveCount(0);
    await expect(page.locator("#connect-agent")).toHaveCount(0);
    // ...and this computer's authorization starts at that OC, again by itself.
    await expect.poll(async () => (await app.evaluate(() => globalThis.openedExternal))
      .some((url) => url.startsWith(`${origin}/v1/auth/client/start?`))).toBe(true);
    // Nothing has been exchanged, so nothing is signed in.
    await expect.poll(async () => (await page.evaluate(() => window.oc.auth.status())).phase).toBe("waiting");
    // The page cannot make the host open any other address as a claim page.
    expect(await page.evaluate(async () => {
      try { await window.oc.openOwnerClaim(); return "opened"; } catch { return "refused"; }
    })).toBe("refused");
    const history = JSON.parse(require("node:fs").readFileSync(
      path.join(await app.evaluate(({ app: electronApp }) => electronApp.getPath("userData")), "connection", "fixture.json"), "utf8")).history;
    expect(history).toContain("owner-continue");
  } finally {
    if (app) await app.close();
    await new Promise((resolve) => server.close(resolve));
  }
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
  const app = await launchElectron(env);
  try {
    const page = await app.firstWindow();
    // A shared release machine can take several seconds to start Electron and
    // the retained runtime process tree; this contract is eventual recovery,
    // not a five-second performance gate.
    await expect(page.locator("#phase")).toHaveText("运行中", { timeout: 15_000 });
    const saved = JSON.parse(fs.readFileSync(path.join(connection, "fixture.json"), "utf8"));
    expect(saved.history.slice(0, 2)).toEqual(["status", "start"]);
  } finally { await app.close(); }
});

test("a failed computer check is explained in plain words before anything is created", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("doctor"), { OC_DESKTOP_FIXTURE_DOCTOR_FAIL: "1" });
  try {
    await firstScreen(app, page);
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
  const app = await launchElectron(env);
  try {
    const page = await app.firstWindow();
    await expect(page.locator("#feedback")).toHaveAttribute("data-error", "true");
    await expect(page.locator("#enter-workspace")).toHaveCount(0);
  } finally { await app.close(); }
});

test("a connect link nobody asked for only shows its target; the person decides", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("connect-link"));
  try {
    await app.evaluate(({ app: electronApp }) => electronApp.emit("open-url", { preventDefault() {} },
      "contextoctopus://connect?origin=https%3A%2F%2Foc.example.com"));
    // A public link may name an address. It must not make the choice or
    // connect on the person's behalf.
    await expect(page.locator("#join-target")).toHaveText("oc.example.com");
    await expect(page.locator("#join-confirm-submit")).toBeVisible();
    // The deep link may arrive while the initial status read is still in
    // flight. Wait for that read instead of racing the host's operation lock.
    await expect.poll(() => page.evaluate(async () => {
      try { return (await window.oc.server.invoke("status")).mode; }
      catch { return "busy"; }
    })).toBe(null);
    // The page cannot claim that an OC was chosen from the account page.
    expect(await page.evaluate(() => window.oc.takeChosenOc())).toMatchObject({ origin: null });
  } finally { await app.close(); }
});

test("connect my OC: the OC picked on the account page comes back and connects without a second question", async ({}, info) => {
  const { server, origin } = await fakeServer();
  let app;
  try {
    const loaded = await launch(info.outputPath("connect-my-oc"));
    app = loaded.app;
    const page = loaded.page;
    await firstScreen(app, page);
    await page.locator("#choose-join").click();
    await page.locator("#choose-from-account").click();
    await expect(page.locator("#account-note")).toContainText("会自动回到这里");
    // The account page is opened to choose, and that alone connects nothing.
    const opened = await app.evaluate(() => globalThis.openedExternal);
    expect(opened).toHaveLength(1);
    expect(`${new URL(opened[0]).pathname}${new URL(opened[0]).search}`).toBe("/account?intent=connect");
    expect(await page.evaluate(() => window.oc.server.invoke("status"))).toMatchObject({ mode: null });
    expect(await page.evaluate(() => window.oc.auth.status())).toMatchObject({ phase: "signed_out" });

    await app.evaluate(({ shell }) => {
      shell.openExternal = async (url) => {
        const started = await fetch(url, { redirect: "manual" });
        const finished = await fetch(started.headers.get("location"), { redirect: "manual" });
        if (!finished.ok) throw new Error(`unexpected auth callback status: ${finished.status}`);
      };
    });
    // The person picks an OC there; the browser hands its address to the app.
    await app.evaluate(({ app: electronApp }, link) => electronApp.emit("second-instance", {}, [link]),
      `contextoctopus://connect?origin=${encodeURIComponent(origin)}`);
    await expect(page).toHaveURL(AGENT_CONNECT, { timeout: 20_000 });
    // Signed in only because that OC exchanged a one-time code for this device.
    expect(server.exchange.code).toBe("fixture-code");
    expect(await page.evaluate(() => window.oc.auth.status())).toMatchObject({ phase: "signed_in", origin });
    // The choice was single-use: a later link is shown, never followed.
    expect(await page.evaluate(() => window.oc.takeChosenOc())).toMatchObject({ origin: null });
  } finally {
    if (app) await app.close();
    await new Promise((resolve) => server.close(resolve));
  }
});

test("a refused approval ends the wait at once; this computer is not signed in", async ({}, info) => {
  const { server, origin } = await fakeServer();
  let app;
  try {
    const loaded = await launch(info.outputPath("refused"));
    app = loaded.app;
    const page = loaded.page;
    await firstScreen(app, page);
    // The OC answers the browser with a refusal instead of a code.
    await app.evaluate(({ shell }) => {
      shell.openExternal = async (url) => {
        const start = new URL(url);
        const target = new URL(start.searchParams.get("redirect_uri"));
        target.searchParams.set("error", "access_denied");
        target.searchParams.set("state", start.searchParams.get("state"));
        await fetch(target, { redirect: "manual" });
      };
    });
    await joinByAddress(page, origin);
    await expect(page.locator("#device-error")).toContainText("不允许");
    await expect(page.locator("#sign-in")).toHaveText("再试一次");
    await expect(page.locator("#skip-agent")).toHaveCount(0);
    expect(server.exchange).toBeUndefined();
    expect(await page.evaluate(() => window.oc.auth.status())).toMatchObject({ phase: "signed_out", failure: "access_denied" });
  } finally {
    if (app) await app.close();
    await new Promise((resolve) => server.close(resolve));
  }
});

test("real Python viewer does not require WSL, Docker or Agent authorization", async ({}, info) => {
  const server = http.createServer((request, response) => {
    response.setHeader("content-type", "application/json");
    // An address is kept only when it answers as an OC this application can work with.
    response.end(JSON.stringify(request.url === "/v1/server-info"
      ? { schema: "oc.server-info/1", api_contract: 1, product_version: "fixture" }
      : { ok: true, service: "oc-app" }));
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: info.outputPath("python-viewer") };
  delete env.OC_DESKTOP_TEST_RUNTIME;
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await launchElectron(env);
  try {
    await app.evaluate(({ shell }) => {
      globalThis.openedExternal = [];
      shell.openExternal = async (url) => { globalThis.openedExternal.push(url); };
    });
    const page = await app.firstWindow();
    // A cold protected Python runtime may need longer than the fixture-backed
    // tests to finish its initial status read on a small Windows VM.
    await expect(page.locator("#phase")).toHaveText("尚未开始", { timeout: 30_000 });
    await firstScreen(app, page);
    await joinByAddress(page, `http://127.0.0.1:${server.address().port}`);
    await expect(page.locator("#phase")).toHaveText("运行中");
    expect(await page.evaluate(() => window.oc.server.invoke("status"))).toMatchObject({ viewerOnly: true, agents: [] });
  } finally { await app.close(); await new Promise((resolve) => server.close(resolve)); }
});
