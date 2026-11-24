import { expect, test } from "@playwright/test";
import type { DesktopConfiguration, DesktopStatus } from "../../workspace/src/platform/desktop";
import type { NativeApiRequest } from "../src/native";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "../../web/ui-contract/fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page); await mockM6KnowledgeSystemApi(page);
  await page.addInitScript(() => {
    let value: DesktopStatus = {
      notifications: { enabled: true, supported: true, error: null },
      shortcut: { accelerator: "Control+Shift+Space", registered: true, error: null },
      updates: { supported: true, phase: "idle", version: null, percent: null, error: null }, storageError: null,
    };
    const listeners = new Set<(value: DesktopStatus) => void>();
    const calls: { action: string; operationId: string | null }[] = [];
    const emit = () => { for (const listener of listeners) listener(value); return value; };
    Object.assign(window, {
      nativeDesktopFixture: { calls },
      oc: {
        platform: "win32",
        api: { request: async (request: NativeApiRequest) => {
          const response = await fetch(request.path, { method: request.method ?? "GET", headers: request.headers, body: request.body });
          return { status: response.status, headers: Object.fromEntries(response.headers), body: await response.text() };
        } },
        server: {
          invoke: async () => ({ mode: "join", endpoint: location.origin, phase: "ready", viewerOnly: true }),
          compatibility: async () => ({ compatible: true }), onState: () => () => {},
        },
        auth: { status: async () => ({ phase: "signed_in", origin: location.origin, account: "e2e" }), onChange: () => () => {} },
        openAccount: async () => {}, openMenu: async () => {}, openExternal: async () => ({ opened: true }),
        desktop: {
          state: async (operationId: string | null = null) => { calls.push({ action: "state", operationId }); return value; },
          configure: async (input: DesktopConfiguration, operationId: string | null = null) => {
            calls.push({ action: "configure", operationId });
            if (input.shortcut?.includes("Alt+O")) {
              value = { ...value, shortcut: { ...value.shortcut, error: "这个快捷键已被占用，请选择其他组合。" } };
              emit(); throw new Error("Shortcut conflict");
            }
            value = { ...value, notifications: { ...value.notifications, enabled: input.notifications ?? value.notifications.enabled },
              shortcut: { accelerator: input.shortcut ?? value.shortcut.accelerator, registered: true, error: null } };
            return emit();
          },
          notify: async () => ({ shown: true }),
          checkUpdate: async () => { value = { ...value, updates: { ...value.updates, phase: "available", version: "0.4.2" } }; return emit(); },
          downloadUpdate: async () => { value = { ...value, updates: { ...value.updates, phase: "downloaded", percent: 100 } }; return emit(); },
          installUpdate: async () => value,
          observe: (listener: (value: DesktopStatus) => void) => { listeners.add(listener); return () => listeners.delete(listener); },
        },
      },
    });
  });
});

test("native settings use the sealed bridge, expose shortcut conflict and retain the actual action across failure reads", async ({ page }) => {
  await page.goto("/cockpit");
  const account = page.getByRole("button", { name: /builder@example.com.*账户菜单/ });
  await account.click();
  await page.getByRole("menuitem", { name: "桌面设置", exact: true }).click();
  const settings = page.getByRole("dialog", { name: "桌面设置", exact: true });
  await expect(settings.getByRole("checkbox", { name: "启用系统通知" })).toBeChecked();
  await settings.getByRole("checkbox", { name: "启用系统通知" }).uncheck();
  await expect(settings.getByRole("checkbox", { name: "启用系统通知" })).not.toBeChecked();
  await settings.getByRole("textbox", { name: "唤起快捷键" }).fill("Ctrl+Alt+O");
  await settings.getByRole("button", { name: "保存快捷键" }).click();
  await expect(settings.getByText("这个快捷键已被占用，请选择其他组合。")).toBeVisible();
  const actions = await page.evaluate(() => (window as Window & { nativeDesktopFixture: { calls: { action: string; operationId: string | null }[] } }).nativeDesktopFixture.calls);
  const failed = actions.filter((action) => action.action === "configure").at(-1)!;
  expect(failed.operationId).toMatch(/^[a-f0-9-]{36}$/);
  expect(actions.at(-1)).toEqual({ action: "state", operationId: failed.operationId });
  await settings.getByRole("button", { name: "检查更新", exact: true }).click();
  await expect(settings.getByRole("button", { name: "下载更新", exact: true })).toBeVisible();
  await settings.getByRole("button", { name: "下载更新", exact: true }).click();
  await expect(settings.getByText("安装包已完成发布描述签名、文件大小和 SHA-256 校验；平台签名状态符合当前发布通道要求。")).toBeVisible();
  await expect(settings.getByRole("button", { name: "重启并安装", exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(account).toBeFocused();
});

test("actual file drop waits for confirmation and uses the existing Project owner with the original file bytes", async ({ page }) => {
  const uploads: { body: unknown; operation: string | undefined }[] = [];
  const ref = "project://algorithm_practice/context/resources/dropped.txt";
  await page.route("**/v1/project-resources/upload", async (route) => {
    uploads.push({ body: route.request().postDataJSON(), operation: route.request().headers()["x-request-id"] });
    await route.fulfill({ json: { ok: true, ref, etag: "uploaded" } });
  });
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice&path=resources");
  await expect(page.locator('[data-resource-path="resources/memory.md"]')).toBeVisible();
  const files = await page.evaluateHandle(() => {
    const transfer = new DataTransfer();
    transfer.items.add(new File(["dropped body"], "dropped.txt", { type: "text/plain" }));
    return transfer;
  });
  await page.locator("[data-desktop-canvas]").dispatchEvent("drop", { dataTransfer: files });
  const confirmation = page.getByRole("dialog", { name: "确认导入文件", exact: true });
  await expect(confirmation).toContainText("algorithm_practice / 资料");
  expect(uploads).toEqual([]);
  await confirmation.getByRole("button", { name: "确认导入", exact: true }).click();
  await expect.poll(() => uploads.length).toBe(1);
  expect(uploads[0]!.body).toEqual({
    subject_ref: "project://algorithm_practice", ref, content: Buffer.from("dropped body").toString("base64"), encoding: "base64",
  });
  expect(uploads[0]!.operation).toMatch(/^[a-f0-9-]{36}$/);
  await expect(confirmation).toHaveCount(0);
});

test("an unsupported file drop is explicit and never navigates the bundled page or uploads", async ({ page }) => {
  await page.goto("/cockpit");
  const documentId = await page.evaluate(() => { document.documentElement.dataset.journey = crypto.randomUUID(); return document.documentElement.dataset.journey; });
  const files = await page.evaluateHandle(() => {
    const transfer = new DataTransfer(); transfer.items.add(new File(["data"], "file.txt")); return transfer;
  });
  await page.locator("[data-desktop-canvas]").dispatchEvent("drop", { dataTransfer: files });
  await expect(page.getByRole("dialog", { name: "当前工作面不接收文件" })).toContainText("文件没有上传或执行");
  expect(await page.evaluate(() => document.documentElement.dataset.journey)).toBe(documentId);
  await expect(page).toHaveURL(/\/cockpit$/);
});
