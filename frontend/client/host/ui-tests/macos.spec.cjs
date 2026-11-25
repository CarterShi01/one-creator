"use strict";

// What only macOS does: where the window buttons sit, the standard menus,
// closing a window without quitting, the Dock menu and a quit question that
// can be seen. These journeys run the real main process in Electron on a Mac;
// everywhere else they are skipped. They were written without a Mac to run
// them on: the first run on one is part of the acceptance in
// docs/runbooks/oc-desktop-mac-acceptance.md.

const { test, expect } = require("@playwright/test");
const { _electron: electron } = require("playwright");
const path = require("node:path");

test.skip(process.platform !== "darwin", "macOS window, menu and Dock behaviour");

async function launch(state, extra = {}) {
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: state,
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"), ...extra };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({
    ...(process.env.OC_DESKTOP_ELECTRON_PATH ? { executablePath: process.env.OC_DESKTOP_ELECTRON_PATH } : {}),
    args: [path.resolve(__dirname, ".."), "--disable-gpu"], env,
  });
  await app.evaluate(({ shell }) => { shell.openExternal = async () => {}; });
  const page = await app.firstWindow();
  await expect(page.locator("#phase")).toHaveText("尚未开始");
  return { app, page };
}

/**
 * Start the OC on this computer and wait until it is running. While the claim
 * is pending the interface asks the runtime every few seconds, and the host
 * runs one operation at a time: quitting in that window gets "an operation is
 * still in progress" instead of the question these journeys are about.
 */
async function startLocalOc(page) {
  await page.locator("#create-submit").click();
  await expect(page.locator("#phase")).toHaveText("运行中", { timeout: 30000 });
  await expect(page.locator("#role-label")).toHaveText("在这台电脑上运行");
}

const menuLabels = (app) => app.evaluate(({ Menu }) => Menu.getApplicationMenu().items.map((item) => item.label));
const windowState = (app) => app.evaluate(({ BrowserWindow }) => {
  const windows = BrowserWindow.getAllWindows();
  return { count: windows.length, visible: windows.map((window) => window.isVisible()) };
});

test("the window buttons sit inside the header and follow it from one screen to the other", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("buttons"));
  try {
    const position = () => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].getWindowButtonPosition());
    // The connection screen's header is 48px high.
    expect(await position()).toEqual({ x: 14, y: 16 });
    const header = await page.locator("[data-connection-header]").boundingBox();
    expect(header.height).toBe(48);
    // Nothing the person can press is under the buttons.
    const brand = await page.locator(".oc-connection__brand").boundingBox();
    expect(brand.x).toBeGreaterThanOrEqual(14 + 56);
    // The workspace header is 40px high; the buttons move when the window does.
    await app.evaluate(({ BrowserWindow }) => {
      BrowserWindow.getAllWindows()[0].webContents.emit("did-navigate-in-page", {}, "oc-app://workspace/cockpit");
    });
    expect(await position()).toEqual({ x: 14, y: 12 });
    await app.evaluate(({ BrowserWindow }) => {
      BrowserWindow.getAllWindows()[0].webContents.emit("did-navigate-in-page", {}, "oc-app://workspace/connect");
    });
    expect(await position()).toEqual({ x: 14, y: 16 });
  } finally { await app.close(); }
});

test("the menu bar has the menus every Mac application has, around the published commands", async ({}, info) => {
  const { app } = await launch(info.outputPath("menus"));
  try {
    await expect.poll(() => menuLabels(app)).toEqual(["OC", "编辑", "工作面", "窗口", "帮助"]);
    const menus = await app.evaluate(({ Menu }) => Object.fromEntries(Menu.getApplicationMenu().items.map((menu) => [
      menu.label, menu.submenu.items.map((item) => (item.role ? item.role.toLowerCase() : item.label || item.type)),
    ])));
    for (const role of ["about", "services", "hide", "hideothers", "unhide"]) expect(menus.OC).toContain(role);
    // Quitting is the product's own command, never the bare system role.
    expect(menus.OC.at(-1)).toBe("退出…");
    expect(menus.OC).not.toContain("quit");
    expect(menus["编辑"].filter((entry) => entry !== "separator")).toEqual(["undo", "redo", "cut", "copy", "paste", "selectall"]);
    for (const role of ["close", "minimize", "zoom", "front"]) expect(menus["窗口"]).toContain(role);
    expect(menus["工作面"]).toContain("togglefullscreen");
    const about = await app.evaluate(({ app: electronApp }) => electronApp.getName());
    expect(about).toBe("OC");
  } finally { await app.close(); }
});

test("closing the last window hides it; the Dock brings it back where it was", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("close"), { OC_DESKTOP_TEST_CLOSE: "1" });
  try {
    await expect.poll(() => menuLabels(app)).toEqual(["OC", "编辑", "工作面", "窗口", "帮助"]);
    const asked = await app.evaluate(({ dialog }) => {
      globalThis.questions = [];
      dialog.showMessageBox = async (_window, options) => { globalThis.questions.push(options.message); return { response: 0 }; };
      return true;
    });
    expect(asked).toBe(true);
    await app.evaluate(({ BrowserWindow }) => { BrowserWindow.getAllWindows()[0].close(); });
    await expect.poll(() => windowState(app)).toEqual({ count: 1, visible: [false] });
    // Nothing was stopped, so nothing was asked.
    expect(await app.evaluate(() => globalThis.questions)).toEqual([]);
    // With no window showing the menu bar still has the way back and the way out.
    expect(await menuLabels(app)).toEqual(["OC", "编辑", "窗口"]);
    const idle = await app.evaluate(({ Menu }) => Menu.getApplicationMenu().items[0].submenu.items.map((item) => item.label));
    expect(idle).toContain("打开 OC");
    expect(idle.at(-1)).toBe("退出…");
    // Clicking the Dock icon is this event.
    await app.evaluate(({ app: electronApp }) => { electronApp.emit("activate"); });
    await expect.poll(() => windowState(app)).toEqual({ count: 1, visible: [true] });
    expect(page.url().startsWith("oc-app://workspace/connect")).toBe(true);
    await expect(page.locator("#create-submit")).toBeVisible();
    await expect.poll(() => menuLabels(app)).toEqual(["OC", "编辑", "工作面", "窗口", "帮助"]);
  } finally { await app.close(); }
});

test("the Dock menu carries what the Windows tray carries", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("dock"));
  try {
    const labels = await app.evaluate(({ app: electronApp }) => electronApp.dock.getMenu().items.map((item) => item.label));
    expect(labels).toEqual(["打开 OC", "连接", "检查 OC 应用更新…"]);
    await app.evaluate(({ app: electronApp }) => {
      electronApp.dock.getMenu().items.find((item) => item.label === "检查 OC 应用更新…").click();
    });
    // Not connected yet: the first-run screen opens its copy of the one application updater.
    await expect(page).toHaveURL("oc-app://workspace/connect");
    await expect(page.locator("details#app-updates")).toHaveJSProperty("open", true);
    await expect(page.getByText("更新只从 OC 官网获取")).toBeVisible();
  } finally { await app.close(); }
});

test("quitting with the window hidden shows the window before it asks what to stop", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("quit"), {
    OC_DESKTOP_TEST_CLOSE: "1", OC_DESKTOP_FIXTURE_OWNER_REQUIRED: "1",
  });
  try {
    await startLocalOc(page);
    await app.evaluate(({ dialog }) => {
      globalThis.questions = [];
      dialog.showMessageBox = async (window, options) => {
        globalThis.questions.push({ visible: window.isVisible(), buttons: options.buttons });
        return { response: 0 };
      };
    });
    await app.evaluate(({ BrowserWindow }) => { BrowserWindow.getAllWindows()[0].close(); });
    await expect.poll(() => windowState(app)).toEqual({ count: 1, visible: [false] });
    await app.evaluate(({ Menu }) => {
      const quit = Menu.getApplicationMenu().items[0].submenu.items.find((item) => item.label === "退出…");
      quit.click();
    });
    // Only the question counts; a notice without choices is not one.
    await expect.poll(() => app.evaluate(() => globalThis.questions.filter((question) => question.buttons)), { timeout: 30000 }).toEqual([
      { visible: true, buttons: ["取消", "继续后台运行", "停止本机运行并退出"] },
    ]);
    // The answer was Cancel: OC is still running, with its window showing.
    expect(await windowState(app)).toEqual({ count: 1, visible: [true] });
  } finally { await app.close(); }
});

test("keeping OC in the background hides every window, and the Dock brings every one back", async ({}, info) => {
  const { app } = await launch(info.outputPath("background"), {
    OC_DESKTOP_TEST_CLOSE: "1", OC_DESKTOP_FIXTURE_OWNER_REQUIRED: "1",
  });
  try {
    const page = await app.firstWindow();
    await startLocalOc(page);
    // A second window, opened the way the interface opens one.
    await page.evaluate(() => window.oc.windows.open("/cockpit"));
    await expect.poll(async () => (await windowState(app)).count).toBe(2);
    // Quit, and answer "keep running in the background".
    await app.evaluate(({ dialog }) => {
      dialog.showMessageBox = async (_window, options) => ({ response: (options.buttons ?? []).indexOf("继续后台运行") });
      // The new window may not have published its commands yet; until it has, Quit is "not available".
      dialog.showErrorBox = () => {};
    });
    await expect.poll(async () => {
      const state = await windowState(app);
      if (state.visible.some(Boolean)) {
        await app.evaluate(({ Menu }) => {
          Menu.getApplicationMenu().items[0].submenu.items.find((item) => item.label === "退出…")?.click();
        });
      }
      return state;
    }, { timeout: 30000, intervals: [1000] }).toEqual({ count: 2, visible: [false, false] });
    expect(await menuLabels(app)).toEqual(["OC", "编辑", "窗口"]);
    await app.evaluate(({ app: electronApp }) => { electronApp.emit("activate"); });
    await expect.poll(() => windowState(app)).toEqual({ count: 2, visible: [true, true] });
  } finally { await app.close(); }
});

test("the page is told when the window enters and leaves full screen", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("full-screen"));
  try {
    expect(await page.evaluate(() => window.oc.windowState.read())).toMatchObject({ fullScreen: false });
    await expect(page.locator("html")).not.toHaveAttribute("data-oc-fullscreen", "");
    const header = page.locator("[data-connection-header]");
    expect(await header.evaluate((element) => getComputedStyle(element).paddingLeft)).toBe("88px");
    await app.evaluate(({ BrowserWindow }) => { BrowserWindow.getAllWindows()[0].setFullScreen(true); });
    // The system animates into full screen; the page hears about it when that is done.
    await expect(page.locator("html")).toHaveAttribute("data-oc-fullscreen", "", { timeout: 20000 });
    expect(await header.evaluate((element) => getComputedStyle(element).paddingLeft)).toBe("16px");
    await app.evaluate(({ BrowserWindow }) => { BrowserWindow.getAllWindows()[0].setFullScreen(false); });
    await expect(page.locator("html")).not.toHaveAttribute("data-oc-fullscreen", "", { timeout: 20000 });
    expect(await header.evaluate((element) => getComputedStyle(element).paddingLeft)).toBe("88px");
  } finally { await app.close(); }
});
