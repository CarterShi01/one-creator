"use strict";
const { test, expect } = require("@playwright/test");
const { _electron: electron } = require("playwright");
const path = require("node:path");
const http = require("node:http");

async function launch(state, extra = {}) {
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: state,
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"), ...extra };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  const page = await app.firstWindow();
  await expect(page.locator("#phase")).toHaveText("尚未连接");
  return { app, page };
}
async function fillIndex(page) {
  await page.locator("#index-endpoint").fill("https://embeddings.example/v1");
  await page.locator("#index-key").fill("fixture-index-secret");
  await page.locator("#index-model").fill("fixture-embedding-model");
  await page.locator("#index-dimension").fill("1536");
}

test("integrated native chrome keeps every application menu behind the visible OC trigger", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("native-chrome"));
  try {
    const chrome = await app.evaluate(({ Menu, BrowserWindow }) => {
      const menu = Menu.getApplicationMenu();
      const window = BrowserWindow.getAllWindows()[0];
      globalThis.nativeMenuRequests = [];
      menu.popup = (options) => globalThis.nativeMenuRequests.push(options.window.id);
      return { labels: menu.items.map((item) => item.label), autoHide: window.isMenuBarAutoHide(),
        platform: process.platform, id: window.id };
    });
    expect(chrome.labels).toEqual(["OC", "编辑", "工作面"]);
    if (chrome.platform === "win32") expect(chrome.autoHide).toBe(true);
    await expect(page.getByRole("button", { name: "应用菜单", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "应用菜单", exact: true }).click();
    expect(await app.evaluate(() => globalThis.nativeMenuRequests)).toEqual([chrome.id]);
    expect(await page.evaluate(() => window.oc.platform)).toBe(chrome.platform);
    const header = await page.locator(".app-header").boundingBox();
    const connection = await page.locator("#connection-control").boundingBox();
    expect(header.height).toBe(48);
    expect(connection.x + connection.width).toBeLessThanOrEqual(header.width - (chrome.platform === "win32" ? 138 : 0));
  } finally { await app.close(); }
});

test("viewer joins without Agent enrollment and keeps native chrome around the isolated Workspace", async ({}, info) => {
  const server = http.createServer((_request, response) => {
    response.setHeader("content-type", "text/html");
    response.end("<!doctype html><h1>Existing Workspace</h1>");
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  let app;
  try {
    const loaded = await launch(info.outputPath("viewer"));
    app = loaded.app;
    const page = loaded.page;
    expect(await app.evaluate(({ Menu }) => Menu.getApplicationMenu().getMenuItemById("workspace-reload").enabled)).toBe(false);
    await page.locator("#choose-join").click();
    await page.locator("#endpoint").fill(origin);
    await page.locator("#join-consent").check();
    await page.getByRole("button", { name: "连接 OC", exact: true }).click();
    await expect(page.locator("#phase")).toHaveText("可达");
    await expect(page.locator("#role-label")).toHaveText("连接态 OC");
    await expect(page.locator("#local-content")).toBeHidden();
    await expect(page.locator("#agent-prompt")).toContainText(`${origin}/setup`);
    const state = await page.evaluate(() => window.oc.invoke("status"));
    expect(state.viewerOnly).toBe(true);
    expect(state.history).not.toContain("connect-agent");
    expect(state.history).not.toContain("enable-execution");
    for (const action of ["join", "connect-agent", "enable-execution", "disable-execution"]) {
      expect(await page.evaluate(async (action) => {
        try { await window.oc.invoke(action, { confirmed: true, agent: "codex" }); return false; } catch { return true; }
      }, action)).toBe(true);
    }
    await expect.poll(() => app.context().pages().filter((candidate) => candidate.url().startsWith(origin)).length).toBe(1);
    const remote = app.context().pages().find((candidate) => candidate.url().startsWith(origin));
    await expect(remote.getByRole("heading", { name: "Existing Workspace" })).toBeVisible();
    expect(await remote.evaluate(() => ({ ipc: typeof window.oc, node: typeof require })))
      .toEqual({ ipc: "undefined", node: "undefined" });
    await expect(page.locator("#connection-control")).toBeVisible();
    await expect(page.locator(".sidebar")).toBeHidden();
    await expect(remote).toHaveURL(`${origin}/cockpit?surface=desktop`);
    expect(await app.evaluate(({ Menu }) => Menu.getApplicationMenu().getMenuItemById("workspace-reload").enabled)).toBe(true);
    const bounds = await app.evaluate(({ BrowserWindow }) => {
      const host = BrowserWindow.getAllWindows()[0];
      const child = host.contentView.children[0];
      return { windows: BrowserWindow.getAllWindows().length, child: child.getBounds(), size: host.getContentSize() };
    });
    expect(bounds.windows).toBe(1);
    expect(bounds.child).toEqual({ x: 0, y: 48, width: bounds.size[0], height: bounds.size[1] - 48 });
    await expect(page.locator("#connection-location")).toHaveText(origin);
    await remote.goto(`${origin}/cockpit?surface=desktop&v=agent`);
    await expect(page.locator("#view-back")).toBeEnabled();
    expect(await app.evaluate(({ Menu }) => Menu.getApplicationMenu().getMenuItemById("workspace-back").enabled)).toBe(true);
    await page.locator("#view-back").click();
    await expect(remote).toHaveURL(`${origin}/cockpit?surface=desktop`);
    await expect(page.locator("#view-forward")).toBeEnabled();
    await page.locator("#view-forward").click();
    await expect(remote).toHaveURL(`${origin}/cockpit?surface=desktop&v=agent`);
    const forbidden = await page.evaluate(async () => {
      try { await window.oc.history("https://other.example"); return false; } catch { return true; }
    });
    expect(forbidden).toBe(true);
    await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setContentSize(1000, 700));
    await expect.poll(() => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].contentView.children[0].getBounds().width)).toBe(1000);
    await expect.poll(() => page.evaluate(() => innerHeight)).toBe(700);
    await page.locator("#connection-control").click();
    await expect(page.locator("#local-content")).toBeVisible();
    expect(await app.evaluate(({ Menu }) => Menu.getApplicationMenu().getMenuItemById("workspace-back").enabled)).toBe(false);
    await expect(page.locator("#account-open")).toBeVisible();
    const accountPosition = await page.locator(".account-card").boundingBox();
    const statusPosition = await page.locator("#connection-control").boundingBox();
    expect(accountPosition.x).toBeLessThan(224);
    expect(accountPosition.y).toBeGreaterThan(300);
    expect(accountPosition.y + accountPosition.height).toBeLessThanOrEqual(700);
    expect(statusPosition.y).toBeLessThan(48);
    expect(statusPosition.x).toBeGreaterThan(500);
    await page.locator("#workspace-nav").click();
    await expect(remote).toHaveURL(`${origin}/cockpit?surface=desktop&v=agent`);
    await expect(page.locator(".sidebar")).toBeHidden();
    await remote.screenshot({ path: info.outputPath("isolated-workspace-view.png") });
    await page.locator("#connection-control").click();
    await page.screenshot({ path: info.outputPath("native-three-step-entry.png") });
    page.once("dialog", (dialog) => dialog.accept());
    await page.locator("#disconnect").click();
    await expect(page.locator("#phase")).toHaveText("尚未连接");
    expect(await page.evaluate(() => window.oc.invoke("status"))).toMatchObject({ mode: null });
  } finally {
    if (app) await app.close();
    await new Promise((resolve) => server.close(resolve));
  }
});

test("create prerequisites fail explicitly without clearing secrets into diagnostics or configuring an Agent", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("create-failure"));
  try {
    await page.locator("#choose-create").click();
    await fillIndex(page);
    await page.locator("#create-consent").check();
    await page.locator("#create-submit").click();
    await expect(page.locator("#feedback")).toContainText("未建立本地主脑");
    await expect(page.locator("#phase")).toHaveText("尚未连接");
    await expect(page.locator("#index-key")).toHaveValue("");
    await expect(page.locator("#diagnostics")).not.toContainText("fixture-index-secret");
  } finally { await app.close(); }
});

test("only a local Brain continues first-owner setup; there is no Agent picker or execution toggle", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("owner"), { OC_DESKTOP_FIXTURE_OWNER_REQUIRED: "1" });
  try {
    await page.locator("#choose-create").click();
    await fillIndex(page);
    await page.locator("#create-consent").check();
    await page.locator("#create-submit").click();
    await expect(page.locator("#phase")).toHaveText("待身份设置");
    await expect(page.locator("#role-label")).toHaveText("主 OC · 本机");
    await expect(page.locator("#authorization-step")).toBeVisible();
    await expect(page.locator("#agent, #connect-agent, #enable-execution")).toHaveCount(0);
    await page.locator("#owner-continue").click();
    await expect(page.locator("#phase")).toHaveText("可达");
  } finally { await app.close(); }
});

test("failed doctor gates indexing inputs before asking for configuration secrets", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("doctor"), { OC_DESKTOP_FIXTURE_DOCTOR_FAIL: "1" });
  try {
    await page.locator("#choose-create").click();
    await expect(page.locator("#feedback")).toContainText("Docker 运行环境未就绪");
    await expect(page.locator("#indexing-config")).toBeHidden();
    await expect(page.locator("#create-submit")).toBeDisabled();
  } finally { await app.close(); }
});

test("unknown backend is visible and does not create another Brain", async ({}, info) => {
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: info.outputPath("broken"),
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"), OC_DESKTOP_FIXTURE_STATUS_FAIL: "1" };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  try {
    const page = await app.firstWindow();
    await expect(page.locator("#phase")).toHaveText("状态未读取");
    await expect(page.locator("#feedback")).toHaveAttribute("data-error", "true");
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
    await expect(page.locator("#phase")).toHaveText("尚未连接");
    await page.locator("#choose-join").click();
    await page.locator("#endpoint").fill(`http://127.0.0.1:${server.address().port}`);
    await page.locator("#join-consent").check();
    await page.getByRole("button", { name: "连接 OC", exact: true }).click();
    await expect(page.locator("#phase")).toHaveText("可达");
    await expect(page.locator("#local-content")).toBeHidden();
    expect(await page.evaluate(() => window.oc.invoke("status"))).toMatchObject({ viewerOnly: true, agents: [] });
  } finally { await app.close(); await new Promise((resolve) => server.close(resolve)); }
});
