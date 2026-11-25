"use strict";

const { test, expect } = require("@playwright/test");
const { _electron: electron } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const { createCredentialStore } = require("../lib/credential-store.cjs");
const { startResourceFixture } = require("./resource-fixture.cjs");

async function launch(backend, profile) {
  fs.mkdirSync(path.join(profile, "connection"), { recursive: true });
  fs.writeFileSync(path.join(profile, "connection", "fixture.json"), JSON.stringify({
    mode: "join", endpoint: backend.origin, phase: "ready", viewerOnly: true, history: [],
  }));
  createCredentialStore({
    file: path.join(profile, "oc-device-sessions.json"),
    encrypt: (value) => Buffer.from(value), decrypt: (value) => value.toString(),
  }).set(backend.origin, { token: backend.device, account: "stream-owner", label: "stream-desktop" });
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: profile,
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs") };
  delete env.ELECTRON_RUN_AS_NODE;
  return electron.launch({
    ...(process.env.OC_DESKTOP_ELECTRON_PATH ? { executablePath: process.env.OC_DESKTOP_ELECTRON_PATH } : {}),
    args: [path.resolve(__dirname, ".."), "--disable-gpu"], env,
  });
}

async function waitForSettledReads(backend, quietMilliseconds = 3_000, timeoutMilliseconds = 12_000) {
  const started = Date.now();
  let quietSince = started;
  let previous = await backend.reads();
  while (Date.now() - started < timeoutMilliseconds) {
    await new Promise((resolve) => setTimeout(resolve, 250));
    const current = await backend.reads();
    if (JSON.stringify(current) !== JSON.stringify(previous)) {
      previous = current;
      quietSince = Date.now();
    } else if (Date.now() - quietSince >= quietMilliseconds) {
      return current;
    }
  }
  throw new Error(`Business reads did not settle: ${JSON.stringify(previous)}`);
}

/** 自动化 › 消息 with every filter off, reached in-app so the document is not reloaded. */
async function openAllMessages(page) {
  await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "自动化", exact: true })).toBeVisible();
  await page.evaluate(() => {
    window.history.pushState(null, "", "/cockpit?v=automation&automation_view=messages&f=all");
    window.dispatchEvent(new Event("cockpit-route-change"));
  });
  await expect(page.getByRole("heading", { name: "消息", exact: true })).toBeVisible();
  await expect(page.locator(".oc-sync-status")).toHaveAttribute("data-live", "live");
}

test("native main-process SSE delivers a real MCP write in 2s without business polling or renderer credentials", async ({}, info) => {
  test.setTimeout(90_000);
  const backend = await startResourceFixture();
  let app;
  try {
    app = await launch(backend, info.outputPath("profile"));
    const page = await app.firstWindow();
    await openAllMessages(page);
    await expect.poll(() => page.evaluate(async () => (await window.oc.resourceChanges.state()).state)).toBe("live");
    const documentId = await page.evaluate(() => {
      window.clientDocumentId = crypto.randomUUID();
      return window.clientDocumentId;
    });
    // 连接 opens from the host mark at the top left, inside the same document.
    await page.locator("[data-desktop-host] button").first().click();
    await page.getByRole("menuitem", { name: "连接详情" }).click();
    await expect(page).toHaveURL("oc-app://workspace/cockpit?v=connection");
    expect(await page.evaluate(() => window.clientDocumentId)).toBe(documentId);
    await page.goBack();
    await expect(page.getByRole("heading", { name: "消息", exact: true })).toBeVisible();
    expect(await page.evaluate(() => window.clientDocumentId)).toBe(documentId);
    await app.evaluate(({ Menu }) => {
      const settings = Menu.getApplicationMenu().items[0].submenu.items.find((item) => item.id === "connection.open");
      if (!settings) throw new Error(JSON.stringify(Menu.getApplicationMenu().items.map((item) => ({
        id: item.id, label: item.label, children: item.submenu?.items.map((child) => ({ id: child.id, label: child.label })),
      }))));
      settings.click();
    });
    await expect(page).toHaveURL("oc-app://workspace/cockpit?v=connection");
    expect(await page.evaluate(() => window.clientDocumentId)).toBe(documentId);
    await page.goBack();
    await expect(page.getByRole("heading", { name: "消息", exact: true })).toBeVisible();
    const connectionButton = page.locator("[data-desktop-host] button").first();
    await connectionButton.focus();
    await page.keyboard.press("Control+k");
    await expect(page.getByRole("dialog", { name: "前往工作面" })).toHaveCount(1);
    await page.keyboard.press("Escape");
    await expect(connectionButton).toBeFocused();
    // Two deliberate trips to Connection remount the Automation start strip.
    // Let those navigation reads finish before measuring the live stream's
    // steady state; the following 16 seconds still cross its 15-second poll.
    const before = await waitForSettledReads(backend);
    expect(before._streams).toMatchObject({ active: 1, total: 1, peak: 1 });
    await page.waitForTimeout(16_000);
    await expect(page.locator(".oc-sync-status")).toHaveAttribute("data-live", "live");
    expect(await backend.reads()).toEqual(before);
    const key = "native-live";
    const started = Date.now();
    await backend.publish(key);
    await expect(page.getByText(`MCP 实时消息 ${key}`, { exact: true }).first()).toBeVisible({ timeout: 2000 });
    expect(Date.now() - started).toBeLessThan(2000);
    const denied = await page.evaluate(async () => {
      try { await window.oc.api.request({ path: "/v1/changes" }); return false; }
      catch { return true; }
    });

    expect(denied).toBe(true);
    const notices = await page.evaluate(async () => [
      await window.oc.resourceChanges.state(), await window.oc.queryPersistence.restore(), await window.oc.diagnostics.read(),
    ]);
    expect(JSON.stringify(notices)).not.toContain(backend.device);
    expect(notices[2].records.some((record) => record.type === "host" && record.content.stage === "ipc"
      && Number.isSafeInteger(record.content.durationMs))).toBe(true);
    const ipc = notices[2].records.filter((record) => record.type === "host" && record.content.stage === "ipc")
      .map((record) => record.content.durationMs).sort((a, b) => a - b);
    console.info(JSON.stringify({ sample: "native-loopback-message", requests: before,
      ipc: { count: ipc.length, medianMs: ipc[Math.floor(ipc.length / 2)], maxMs: ipc.at(-1) } }));
    const frames = await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().length);
    expect(frames).toBe(1);
    await backend.reset();
    await expect.poll(() => page.evaluate(async () => (await window.oc.resourceChanges.state()).state)).toBe("degraded");
    await backend.publish("missed-during-gap");
    await expect(page.getByText("MCP 实时消息 missed-during-gap", { exact: true }).first()).toBeVisible({ timeout: 5000 });
    await expect.poll(() => page.evaluate(async () => (await window.oc.resourceChanges.state()).state)).toBe("live");
  } finally {
    if (app) await app.close();
    await backend.close();
  }
});

test("resource windows share one main stream and restore scoped locations and geometry", async ({}, info) => {
  test.setTimeout(90_000);
  const backend = await startResourceFixture();
  const profile = info.outputPath("window-profile");
  let app;
  try {
    app = await launch(backend, profile);
    let first = await app.firstWindow();
    await openAllMessages(first);
    const opened = app.waitForEvent("window");
    await first.getByRole("button", { name: "在新窗口打开", exact: true }).click();
    let second = await opened;
    await expect(second.getByRole("heading", { name: "消息", exact: true })).toBeVisible();
    await expect.poll(() => second.evaluate(async () => (await window.oc.resourceChanges.state()).state)).toBe("live");
    expect((await backend.reads())._streams).toMatchObject({ active: 1, total: 1, peak: 1 });
    await second.evaluate(async () => {
      const state = await window.oc.server.invoke("status");
      if (state.phase !== "ready") throw new Error("Secondary frame IPC rejected");
    });
    await backend.publish("both-windows");
    for (const page of [first, second]) await expect(page.getByText("MCP 实时消息 both-windows", { exact: true }).first()).toBeVisible();
    const closedWindow = app.waitForEvent("window");
    await second.evaluate(() => window.oc.windows.open("/cockpit?v=automation"));
    const third = await closedWindow;
    await third.close();
    await expect.poll(() => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().length)).toBe(2);
    const geometry = await app.evaluate(({ BrowserWindow, screen }) => {
      const windows = BrowserWindow.getAllWindows(), area = screen.getPrimaryDisplay().workArea;
      windows[0].setBounds({ x: area.x + 20, y: area.y + 20, width: Math.min(1100, area.width - 20), height: Math.min(760, area.height - 20) });
      windows[1].setBounds({ x: area.x + 30, y: area.y + 30, width: Math.min(1180, area.width - 30), height: Math.min(820, area.height - 30) });
      return windows.map((window) => window.getNormalBounds());
    });
    await app.close();
    app = await launch(backend, profile);
    await expect.poll(() => app.windows().length).toBe(2);
    [first, second] = app.windows();
    for (const page of [first, second]) await expect(page.getByRole("heading", { name: "消息", exact: true })).toBeVisible();
    expect(await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().map((window) => window.getNormalBounds()))).toEqual(geometry);
    const requests = await backend.reads();
    expect(requests._streams.active).toBe(1);
    expect(requests._streams.peak).toBe(1);
  } finally {
    if (app) await app.close();
    await backend.close();
  }
});

test("an ordinary external file edit refreshes the native reader without importing Project metadata", async ({}, info) => {
  const backend = await startResourceFixture();
  let app;
  try {
    app = await launch(backend, info.outputPath("file-profile"));
    const page = await app.firstWindow();
    await expect(page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "自动化", exact: true })).toBeVisible();
    await page.goto("oc-app://workspace/cockpit?v=system&system=files&path=projects%2Fwatch%2Fresources%2Fnote.md");
    const reader = page.getByRole("article", { name: "projects/watch/resources/note.md", exact: true });
    await expect(reader).toContainText("watcher-before");
    await expect.poll(() => page.evaluate(async () => (await window.oc.resourceChanges.state()).state)).toBe("live");
    const started = Date.now();
    await backend.editFile("watcher-after");
    await expect(reader).toContainText("watcher-after", { timeout: 2000 });
    expect(Date.now() - started).toBeLessThan(2000);
    await page.evaluate(() => {
      window.observedCardChange = false;
      window.oc.resourceChanges.observe((notice) => {
        if (notice.type === "change" && notice.change.id === "projects/watch/project.md") window.observedCardChange = true;
      });
    });
    await backend.editFile("---\ntitle: This must not replace the Project row\n---\n", true);
    await expect.poll(() => page.evaluate(() => window.observedCardChange)).toBe(true);
    const project = await page.evaluate(async () => {
      const response = await window.oc.api.request({ path: "/v1/projects" });
      return JSON.parse(response.body);
    });
    expect(project.projects.map((row) => row.slug)).toEqual(["watch"]);
    expect(project.projects[0].title).toBe("Watch");
  } finally {
    if (app) await app.close();
    await backend.close();
  }
});
