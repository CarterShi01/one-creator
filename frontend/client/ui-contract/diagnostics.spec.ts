import { expect, test } from "@playwright/test";

test("diagnostics work on the connection screen, filter read-only records, disable, clear and export", async ({ page }) => {
  await page.addInitScript(() => {
    let enabled = true;
    let exported = 0;
    let cleared = 0;
    const records: { time: string; sessionId: string; operationId: string | null; type: string; content: Record<string, unknown> }[] = [];
    const snapshot = (operationId: string | null = null) => ({
      sessionId: "session-fixture", enabled, error: null,
      records: records.filter((record) => !operationId || record.operationId === operationId),
    });
    const state = { mode: null, endpoint: null, phase: "unconfigured" };
    Object.assign(window, {
      oc: {
        platform: "win32",
        api: { request: async () => ({ status: 404, headers: {}, body: "{}" }) },
        server: { invoke: async () => state, compatibility: async () => ({ compatible: false }), onState: () => () => {} },
        auth: {
          status: async () => ({ phase: "signed_out", origin: null }),
          signOut: async () => ({ phase: "signed_out", origin: null }),
          onChange: () => () => {},
        },
        openAccount: async () => {},
        openMenu: async () => {},
        diagnostics: {
          append: async (entry: typeof records[number]) => {
            if (enabled) records.push({ ...entry, time: new Date().toISOString(), sessionId: "session-fixture" });
          },
          read: async (operationId: string | null = null) => snapshot(operationId),
          setEnabled: async (value: boolean) => { enabled = value; return snapshot(); },
          clear: async () => { records.splice(0); cleared += 1; return snapshot(); },
          export: async () => { exported += 1; return true; },
        },
      },
      diagnosticsFixture: { records, state: () => ({ enabled, exported, cleared }) },
    });
  });
  await page.goto("/connect");
  await expect(page.getByRole("heading", { name: "先登录你的 OC 账户" })).toBeVisible();
  await page.evaluate(() => {
    const button = document.createElement("button");
    button.textContent = "private-user-input";
    document.body.append(button);
    button.click();
    button.remove();
    window.dispatchEvent(new ErrorEvent("error", { error: new Error("private-error-message") }));
  });
  const entries = await page.evaluate(() => (window as Window & { diagnosticsFixture: { records: unknown[] } }).diagnosticsFixture.records);
  expect(JSON.stringify(entries)).not.toContain("private");
  expect(JSON.stringify(entries)).toContain('"event":"uncaught"');
  await page.keyboard.press("Control+Shift+L");
  const dialog = page.getByRole("dialog", { name: "设置 › 诊断" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByLabel("记录操作日志")).toBeChecked();
  await dialog.getByRole("button", { name: "刷新日志" }).click();
  await expect(dialog.getByRole("region", { name: "只读操作日志" })).toContainText('"event":"click"');
  await dialog.getByLabel("按操作号筛选").fill("missing");
  await dialog.getByRole("button", { name: "刷新日志" }).click();
  await expect(dialog.locator("pre")).toHaveText("暂无日志。");
  await dialog.getByRole("button", { name: "导出诊断日志", exact: true }).click();
  await dialog.getByLabel("记录操作日志").uncheck();
  await expect(dialog.getByLabel("记录操作日志")).not.toBeChecked();
  await dialog.getByRole("button", { name: "清空日志", exact: true }).click();
  await page.getByRole("alertdialog", { name: "确认清空日志" }).getByRole("button", { name: "确认清空" }).click();
  await expect(dialog.locator("pre")).toHaveText("暂无日志。");
  const result = await page.evaluate(() => (window as Window & { diagnosticsFixture: { state(): unknown } }).diagnosticsFixture.state());
  expect(result).toEqual({ enabled: false, exported: 1, cleared: 1 });
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("heading", { name: "先登录你的 OC 账户" })).toBeVisible();
});
