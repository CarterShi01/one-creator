import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import type { NativeApiRequest } from "../src/native";
import {
  mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi, mockReportedAutomationApi,
} from "../../web/ui-contract/fixtures";

/**
 * The management scope: three corners (host top left, this application bottom
 * left, the person top right), 主机 as 概览 · 文件 · 成员 · 运行状态, 应用设置
 * and 连接 as pages, one page skeleton (breadcrumb → tabs → operations → content).
 */
const shot = (page: Page, name: string) => page.screenshot({ path: join("output", "management-scope", `${name}.png`) });

interface FakeOptions { readonly mode: "join" | "create"; readonly phase?: string; readonly update?: string }

async function nativeHost(page: Page, { mode, phase = "ready", update = "idle" }: FakeOptions) {
  await page.addInitScript(({ mode, phase, update }) => {
    const endpoint = mode === "join" ? "https://oc.example.cloud" : location.origin;
    let updateState = {
      phase: update, currentVersion: "0.5.2", availableVersion: update === "idle" || update === "up-to-date" ? null : "0.5.3", channel: "dev-preview",
      releaseNotes: [], progress: update === "downloaded" ? 1 : 0, rollbackReady: update === "downloaded", rollbackIssue: null, lastUpdate: null, error: null,
    };
    const updateListeners = new Set<(value: typeof updateState) => void>();
    const calls: string[] = [];
    let state = { mode, endpoint, phase, viewerOnly: true };
    const stateListeners = new Set<(value: typeof state) => void>();
    Object.assign(window, {
      nativeFixture: { calls },
      oc: {
        platform: "win32",
        api: { request: async (request: NativeApiRequest) => {
          const response = await fetch(request.path, { method: request.method ?? "GET", headers: request.headers, body: request.body });
          return { status: response.status, headers: Object.fromEntries(response.headers), body: await response.text() };
        } },
        server: {
          invoke: async (action: string) => {
            calls.push(`server:${action}`);
            if (action === "stop") state = { ...state, phase: "stopped" };
            if (action === "start") state = { ...state, phase: "ready" };
            for (const listener of stateListeners) listener(state);
            return { state };
          },
          compatibility: async () => ({ compatible: true, productVersion: "0.5.2" }),
          onState: (listener: (value: typeof state) => void) => { stateListeners.add(listener); return () => stateListeners.delete(listener); },
        },
        auth: {
          status: async () => ({ phase: "signed_in", origin: endpoint, account: "builder@example.com" }),
          signIn: async () => ({ phase: "signed_in", origin: endpoint }), cancel: async () => ({ phase: "signed_out", origin: endpoint }),
          signOut: async () => { calls.push("auth:signOut"); return { phase: "signed_out", origin: endpoint }; },
          onChange: () => () => {},
        },
        updates: {
          status: async () => updateState,
          check: async () => { calls.push("updates:check"); updateState = { ...updateState, phase: "available", availableVersion: "0.5.3" }; for (const l of updateListeners) l(updateState); return updateState; },
          download: async () => { calls.push("updates:download"); updateState = { ...updateState, phase: "downloaded", progress: 1, rollbackReady: true }; for (const l of updateListeners) l(updateState); return updateState; },
          install: async () => { calls.push("updates:install"); return updateState; },
          onChange: (listener: (value: typeof updateState) => void) => { updateListeners.add(listener); return () => updateListeners.delete(listener); },
        },
        desktop: {
          state: async () => ({ notifications: { enabled: true, supported: true, error: null }, shortcut: { accelerator: "Control+Shift+Space", registered: true, error: null }, autostart: { enabled: false, supported: true, error: null }, storageError: null }),
          configure: async () => ({ notifications: { enabled: true, supported: true, error: null }, shortcut: { accelerator: "Control+Shift+Space", registered: true, error: null }, autostart: { enabled: false, supported: true, error: null }, storageError: null }),
          notify: async () => ({ shown: true }),
          observe: () => () => {},
        },
        openAccount: async () => { calls.push("account"); }, openMenu: async () => {}, openExternal: async () => ({ opened: true }),
      },
    });
  }, { mode, phase, update });
}

async function hostApis(page: Page, { managed }: { readonly managed: boolean }) {
  await page.route("**/v1/system/address", (route) => route.fulfill({ json: {
    schema: "oc.instance-address/1", managed, placement: managed ? "private-cloud" : "local", public_host: managed ? "oc.example.cloud" : null,
    address_kind: managed ? "domain" : null, origin: managed ? "https://oc.example.cloud" : "http://127.0.0.1:8787", pending_host: null,
    certificate: managed ? { not_after: "2027-02-11T00:00:00Z", issuer: "Let's Encrypt", valid: true } : null, last_change: null, can_change: managed,
  } }));
  await page.route("**/v1/system/update", (route) => route.fulfill({ json: {
    schema: "oc.instance-update/1", managed, automatic: managed, current_release: "0.5.2", current_version: "0.5.2", phase: "ready",
    updated: false, can_update: managed, updated_at: new Date(Date.now() - 2 * 3600_000).toISOString(),
  } }));
}

const entry = (path: string, kind: "dir" | "file", area: string, editable: boolean, size: number | null = null, modified = "2026-11-24T01:41:00Z") => ({
  name: path.split("/").at(-1), path, kind, size, modified_at: modified, editable, area,
});
const trees: Record<string, unknown[]> = {
  "": [entry("projects", "dir", "projects", true), entry("team", "dir", "team", false), entry("work", "dir", "work", false)],
  projects: [entry("projects/website", "dir", "projects", true), entry("projects/reading", "dir", "projects", true)],
  "projects/website": [
    entry("projects/website/assets", "dir", "projects", true, null, "2026-11-24T02:20:00Z"),
    entry("projects/website/homepage.md", "file", "projects", true, 3277, "2026-11-24T01:41:00Z"),
    entry("projects/website/release-notes.md", "file", "projects", true, 1126, "2026-11-23T10:02:00Z"),
  ],
  "projects/reading": [], team: [], work: [],
};

async function mockSpace(page: Page) {
  await page.route((url) => url.pathname === "/v1/space/tree", (route) => {
    const path = new URL(route.request().url()).searchParams.get("path") ?? "";
    const entries = trees[path];
    return entries ? route.fulfill({ json: { path, local_path: null, entries } }) : route.fulfill({ status: 404, json: { detail: "not found" } });
  });
  await page.route((url) => url.pathname === "/v1/space/file", (route) => route.fulfill({ json: {
    path: new URL(route.request().url()).searchParams.get("path"), area: "projects", editable: true, media_type: "text/markdown", etag: "e1", size: 3277,
    text: "# 首页\n\n一句话说清楚这是什么，给谁用。\n\n第二段写三个最常见的用法……",
  } }));
  await page.route((url) => url.pathname === "/v1/space/history", (route) => route.fulfill({ json: { next_cursor: null, entries: [
    { id: "h2", source: "files", at: "2026-11-24T01:41:00Z", actor: "Claude Code", op: "write", path: "projects/website/homepage.md", size: 3277, before: "a", after: "b" },
    { id: "h1", source: "files", at: "2026-11-23T10:02:00Z", actor: "Carter", op: "write", path: "projects/website/release-notes.md", size: 1126, before: null, after: "c" },
  ] } }));
}

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page); await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
  // Registered last so it answers before the shared fixtures' empty space.
  await mockSpace(page);
});

test("three corners: host top left, this application bottom left, the person top right", async ({ page }) => {
  await nativeHost(page, { mode: "join", update: "downloaded" });
  await hostApis(page, { managed: true });
  await page.goto("/cockpit?v=system");
  await expect(page.locator("[data-desktop-host]")).toContainText("oc.example.cloud");
  // 主机 is 概览 · 文件 · 成员 · 运行状态, and the only 设置 in the window is this application's.
  const navigation = page.getByRole("navigation", { name: "业务导航", exact: true });
  for (const name of ["概览", "文件", "成员", "运行状态"]) await expect(navigation.getByRole("link", { name, exact: true })).toBeVisible();
  await expect(navigation).not.toContainText("设置");
  const corner = page.locator("[data-desktop-app-corner]");
  await expect(corner.getByRole("link", { name: /应用设置/ })).toBeVisible();
  await expect(corner).toContainText("有更新");
  // The page has no title row: its name is the breadcrumb, its summary follows it.
  await expect(page.getByRole("navigation", { name: "工作面路径" })).toContainText("运行中心/概览");
  await expect(page.locator("#oc-page-summary")).toContainText("oc.example.cloud");
  await expect(page.locator(".oc-identity-band h1")).toHaveClass(/oc-visually-hidden/);
  await shot(page, "01-host-overview");
  await page.getByRole("button", { name: /builder@example.com|账户菜单/ }).first().click();
  const menu = page.getByRole("menu", { name: "账户菜单" });
  await expect(menu.getByRole("menuitem")).toHaveText([/用户中心/, /OC 账户 ↗/, "退出登录"]);
  await shot(page, "02-account-menu");
  await menu.getByRole("menuitem", { name: "退出登录" }).click();
  const confirm = page.getByRole("alertdialog", { name: "在这台电脑上退出登录？" });
  await expect(confirm).toContainText("oc.example.cloud");
  await expect(confirm).toContainText("你的 OC 账户、其他设备和所有数据都不受影响");
  await shot(page, "03-sign-out-confirm");
  await confirm.getByRole("button", { name: "取消" }).click();
  await page.locator("[data-desktop-host] button").first().click();
  const hostMenu = page.getByRole("menu", { name: "主机" });
  await expect(hostMenu.getByRole("menuitem")).toHaveText(["连接详情", "换一台主机…", "断开"]);
  await shot(page, "04-host-menu");
});

test("主机 › 概览 shows place, version and automatic update; checking now is confirmed and calls only the host", async ({ page }) => {
  await nativeHost(page, { mode: "join" });
  await hostApis(page, { managed: true });
  const requested: string[] = [];
  await page.route("**/v1/system/update", async (route) => {
    if (route.request().method() === "POST") { requested.push("POST"); await route.fulfill({ json: { schema: "oc.instance-update/1", managed: true, automatic: true, current_release: "0.5.2", current_version: "0.5.2", phase: "requested", can_update: true } }); }
    else await route.fallback();
  });
  await page.goto("/cockpit?v=system");
  await expect(page.getByText("已开启 · 每 6 小时检查一次")).toBeVisible();
  await page.getByRole("button", { name: "现在检查" }).click();
  const confirm = page.getByRole("alertdialog", { name: "更新 oc.example.cloud 上的 OC？" });
  await expect(confirm).toContainText("这台电脑上的 OC 应用不会被更新");
  await confirm.getByRole("button", { name: "更新 oc.example.cloud 上的 OC" }).click();
  await expect.poll(() => requested.length).toBe(1);
  const calls = await page.evaluate(() => (window as unknown as { nativeFixture: { calls: string[] } }).nativeFixture.calls);
  expect(calls.filter((call) => call.startsWith("updates:"))).toEqual([]);
});

test("a host on this computer has no separate update; its version follows the OC application", async ({ page }) => {
  await nativeHost(page, { mode: "create" });
  await hostApis(page, { managed: false });
  await page.goto("/cockpit?v=system");
  await expect(page.locator("[data-desktop-host]")).toContainText("这台电脑");
  await expect(page.getByText("随 OC 应用一起更新，不需要单独操作。")).toBeVisible();
  await expect(page.getByRole("button", { name: "现在检查" })).toHaveCount(0);
  await shot(page, "05-local-overview");
});

test("应用设置 is a page with 通用 · 外观 · 关于与更新 · 诊断; updating calls only the application updater", async ({ page }) => {
  await nativeHost(page, { mode: "join" });
  await hostApis(page, { managed: true });
  await page.goto("/cockpit?v=system");
  await page.keyboard.press("Control+,");
  await expect(page).toHaveURL(/v=settings/);
  await expect(page.getByRole("navigation", { name: "应用设置" }).getByRole("link")).toHaveText(["通用", "外观", "关于与更新", "诊断"]);
  await expect(page.getByRole("checkbox", { name: "启用系统通知" })).toBeChecked();
  await page.getByRole("navigation", { name: "应用设置" }).getByRole("link", { name: "关于与更新" }).click();
  await page.getByRole("button", { name: "检查更新" }).click();
  await page.getByRole("button", { name: "下载更新" }).click();
  await expect(page.getByText("OC 应用 0.5.3 已准备好")).toBeVisible();
  await expect(page.getByText("oc.example.cloud 上的 OC不会被更新，也不会中断。")).toBeVisible();
  await expect(page.locator("[data-desktop-app-corner]")).toContainText("有更新");
  await shot(page, "06-app-settings-updates");
  await page.getByRole("button", { name: "重启并更新" }).click();
  const calls = await page.evaluate(() => (window as unknown as { nativeFixture: { calls: string[] } }).nativeFixture.calls);
  expect(calls.filter((call) => call.startsWith("updates:"))).toEqual(["updates:check", "updates:download", "updates:install"]);
  await page.getByRole("navigation", { name: "应用设置" }).getByRole("link", { name: "诊断" }).click();
  await expect(page.getByRole("button", { name: "准备卸载" })).toBeVisible();
  await page.getByRole("navigation", { name: "应用设置" }).getByRole("link", { name: "外观" }).click();
  await shot(page, "07-app-settings-appearance");
});

test("连接 shows this computer → connection → host, status only, and the host segment turns red when it cannot be reached", async ({ page }) => {
  await nativeHost(page, { mode: "join", phase: "offline" });
  await hostApis(page, { managed: true });
  await page.goto("/cockpit?v=connection");
  await expect(page.getByRole("navigation", { name: "工作面路径" })).toContainText("连接");
  const chain = page.locator(".oc-connection-page__chain");
  await expect(chain.getByRole("article", { name: "这台电脑" })).toContainText("OC 应用 0.5.2");
  await expect(chain.getByRole("article", { name: "主机" })).toContainText("oc.example.cloud");
  await expect(chain.getByRole("article", { name: "主机" })).toHaveAttribute("data-tone", "wait");
  await expect(page.getByRole("button", { name: /更新/ })).toHaveCount(0);
  await expect(page.locator(".oc-connection-page__problem")).toContainText("问题出在主机这一段");
  await shot(page, "08-connection-unreachable");
});

test("a local host can be stopped from 连接 after a confirmation that names it", async ({ page }) => {
  await nativeHost(page, { mode: "create" });
  await hostApis(page, { managed: false });
  await page.goto("/cockpit?v=connection");
  await page.getByRole("button", { name: "停止这台电脑上的 OC" }).click();
  const confirm = page.getByRole("alertdialog", { name: "停止这台电脑上的 OC？" });
  await expect(confirm).toContainText("Agent 和其他设备暂时用不了");
  await shot(page, "09-connection-local-stop");
  await confirm.getByRole("button", { name: "停止" }).click();
  await expect(page.getByRole("button", { name: "启动这台电脑上的 OC" })).toBeVisible();
});

test("主机 › 文件 works like a file manager: folders, path, sortable list, preview; keyboard opens and goes up", async ({ page }) => {
  await nativeHost(page, { mode: "join" });
  await hostApis(page, { managed: true });
  await page.goto("/cockpit?v=system&system=files&path=projects%2Fwebsite");
  const list = page.getByRole("table", { name: "文件夹内容" });
  await expect(list).toBeVisible();
  await expect(list.getByRole("columnheader")).toHaveText([/名称/, /修改时间/, /修改者/, /大小/]);
  await expect(page.getByRole("navigation", { name: "当前路径" })).toContainText("空间");
  const first = list.locator("tbody tr").first();
  await first.click();
  await expect(first).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("complementary", { name: "预览" })).toBeVisible();
  await expect(list.getByRole("row", { name: /homepage\.md/ })).toContainText("Claude Code");
  await shot(page, "10-files");
  await first.press("Enter");
  await expect(page).toHaveURL(/path=projects%2Fwebsite%2Fassets$/);
  await page.keyboard.press("Alt+ArrowLeft");
  await expect(page).toHaveURL(/path=projects%2Fwebsite$/);
  // Back in the folder, the same entry is still selected.
  await expect(list.locator('tbody tr[aria-selected="true"]')).toContainText("assets");
  await list.locator('tbody tr[aria-selected="true"]').press("Backspace");
  await expect(page).toHaveURL(/path=projects$/);
  await page.goto("/cockpit?v=system&system=files&path=projects%2Fwebsite");
  await list.getByRole("row", { name: /homepage\.md/ }).click();
  await expect(page.getByRole("complementary", { name: "预览" })).toContainText("Claude Code");
  await shot(page, "10b-files-preview");
});

test("pages share one skeleton: operations on top, no tab row, no title row", async ({ page }) => {
  await nativeHost(page, { mode: "join" });
  await hostApis(page, { managed: true });
  await page.goto("/cockpit?v=work");
  // 工作 has no 看板 | 依赖图 tabs any more: the graph is a state of an opened Task.
  await expect(page.getByRole("toolbar", { name: "功能区" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "工作视图" })).toHaveCount(0);
  await expect(page.locator(".oc-resource-page h1:not(.oc-visually-hidden)")).toHaveCount(0);
  await shot(page, "11-work-skeleton");
  await page.goto("/cockpit?v=agent");
  await expect(page.getByRole("toolbar", { name: "功能区" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Agent 视图" })).toHaveCount(0);
  await shot(page, "12-agent-skeleton");
  await page.goto("/cockpit?v=automation&automation_view=messages");
  await expect(page.locator(".oc-page-tabs[data-navigation-level='domain']")).toBeHidden();
  await shot(page, "13-messages-skeleton");
  await page.goto("/cockpit?v=system&system=health");
  await expect(page.getByRole("navigation", { name: "运行状态" }).getByRole("link")).toHaveText(["健康", "架构"]);
  await shot(page, "14-status-skeleton");
});
