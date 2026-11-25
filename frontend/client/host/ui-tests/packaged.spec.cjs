"use strict";

const { test, expect } = require("@playwright/test");
const { _electron: electron } = require("playwright");
const path = require("node:path");

test("installed native application opens without a backend and uses explicitly isolated product state", async ({}, info) => {
  test.skip(process.env.OC_DESKTOP_PACKAGED !== "1", "Requires the actual native package build.");
  const stateRoot = info.outputPath("native-product");
  const env = { ...process.env };
  for (const key of ["ELECTRON_RUN_AS_NODE", "OC_DESKTOP_TEST", "OC_DESKTOP_TEST_STATE", "OC_DESKTOP_TEST_RUNTIME"]) delete env[key];
  const app = await electron.launch({
    executablePath: process.env.OC_DESKTOP_PACKAGED_EXECUTABLE,
    args: [`--oc-state-root=${stateRoot}`, "--disable-gpu"],
    env,
  });
  try {
    const page = await app.firstWindow();
    expect(await app.evaluate(({ app }) => app.isPackaged)).toBe(true);
    expect(await app.evaluate(({ app }) => app.getPath("userData"))).toBe(path.join(stateRoot, "browser-profile"));
    expect(page.url().startsWith("oc-app://workspace/connect")).toBe(true);
    await expect(page.locator("#phase")).toHaveText("尚未开始", { timeout: 15000 });
    // First run starts with the real choice: no sign-in page, no browser window.
    await app.evaluate(({ shell }) => { shell.openExternal = async () => {}; });
    await expect(page.locator("#official-sign-in, #sign-in-continue")).toHaveCount(0);
    await expect(page.locator("#create-submit")).toBeVisible();
    await expect(page.locator("#choose-join")).toBeVisible();
    // Both systems update in the app: Windows through its installer, macOS by
    // replacing the application bundle.
    if (["win32", "darwin"].includes(process.platform)) {
      await app.evaluate(({ Menu }) => {
        const updates = Menu.getApplicationMenu()?.items
          .flatMap((item) => item.submenu?.items ?? [])
          .find((item) => item.label === "检查 OC 应用更新…");
        if (!updates) throw new Error("native update menu item is missing");
        updates.click();
      });
      // Not connected yet, so the Workspace cannot open: the first-run screen shows the same application updater.
      await expect(page).toHaveURL("oc-app://workspace/connect");
      const updates = page.locator("details#app-updates");
      await expect(updates).toHaveJSProperty("open", true);
      await expect(updates.getByText(`OC 应用 ${await app.evaluate(({ app }) => app.getVersion())} · 这台电脑`)).toBeVisible();
      await expect(updates.getByText("更新只从 OC 官网获取")).toBeVisible();
    }
    // Opening the native update route remounts the connection screen and
    // starts its own status read. Wait for that read instead of racing the
    // host's single-operation lock with the assertion below.
    await expect.poll(() => page.evaluate(async () => {
      try { return (await window.oc.server.invoke("status")).mode; }
      catch { return "busy"; }
    }), { timeout: 15000 }).toBe(null);
    const state = await page.evaluate(() => window.oc.server.invoke("status"));
    expect(state.mode).toBeNull();
    expect(state.phase).toBe("unconfigured");
    const rejected = await page.evaluate(async () => {
      try {
        await window.oc.server.invoke("join", { endpoint: "http://untrusted.example", confirmed: true });
        return false;
      } catch { return true; }
    });
    expect(rejected).toBe(true);
    await page.screenshot({ path: info.outputPath("native-first-window.png"), fullPage: true });
  } finally { await app.close(); }
});
