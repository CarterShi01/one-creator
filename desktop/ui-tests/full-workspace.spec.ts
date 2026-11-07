import { test, expect, _electron as electron, type Page } from "@playwright/test";
import path from "node:path";
import {
  mockProbeApi, mockHomeApi, mockM5Api, mockM6TodayApi,
  mockM6KnowledgeSystemApi, mockReportedAutomationApi, mockM8OperationsApi, mockM9WorkbenchApi,
} from "../../cockpit/web-next/ui-contract/fixtures";

async function mockWorkspace(page: Page) {
  await mockProbeApi(page);
  await mockHomeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9WorkbenchApi(page);
}

test("actual desktop hosts all shared business navigation without a second shell or native privileges", async ({ baseURL }, info) => {
  if (!baseURL) throw new Error("The shared workspace fixture server must supply its origin.");
  const env = { ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: info.outputPath("profile"),
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs") };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  try {
    const local = await app.firstWindow();
    await expect(local.locator("#phase")).toHaveText("尚未连接");
    const initialDocument = (url: URL) => url.href === `${baseURL}/cockpit?surface=desktop`;
    await app.context().route(initialDocument, (route) => route.fulfill({
      contentType: "text/html", body: "<!doctype html><title>Workspace fixture bootstrap</title>",
    }));
    await local.locator("#choose-join").click();
    await local.locator("#endpoint").fill(baseURL);
    await local.locator("#join-consent").check();
    await local.getByRole("button", { name: "连接 OC", exact: true }).click();
    await expect(local.locator("#phase")).toHaveText("可达");
    await expect(local.locator("#local-content")).toBeHidden({ timeout: 30000 });
    await expect.poll(() => app.context().pages().filter((page) => page.url().startsWith(baseURL)).length).toBe(1);
    const remote = app.context().pages().find((page) => page.url().startsWith(baseURL));
    if (!remote) throw new Error("The native host must create the isolated remote workspace.");
    await mockWorkspace(remote);
    await app.context().unroute(initialDocument);
    await remote.reload();
    await expect(remote.locator('meta[name="oc-frontend-surface"]')).toHaveAttribute("content", "desktop");
    await expect(remote.getByRole("heading", { level: 1, name: "待我处理" })).toBeVisible();
    const navigation = remote.getByRole("navigation", { name: "业务导航" });
    for (const label of ["消息", "外部 Agent", "Agent", "空间", "系统"]) {
      await expect(navigation.getByRole("link", { name: label, exact: true })).toBeVisible();
    }
    await expect(navigation).toHaveCount(1);
    await expect(remote.locator(".oc-system-top-bar")).toHaveCount(0);
    await expect(local.locator(".sidebar")).toBeHidden();
    await expect(local.locator("#connection-control")).toBeVisible();
    expect(await remote.evaluate(() => ({
      ipc: "oc" in window ? typeof window.oc : "undefined",
      node: "require" in window ? typeof window.require : "undefined",
    })))
      .toEqual({ ipc: "undefined", node: "undefined" });
    await navigation.getByRole("link", { name: "Agent", exact: true }).click();
    await expect(navigation.getByRole("link", { name: "Agent 与连接", exact: true })).toBeVisible();
    await navigation.getByRole("link", { name: "Agent 与连接", exact: true }).click();
    await expect(remote).toHaveURL(/agent_view=connections/);
    expect(new URL(remote.url()).searchParams.get("surface")).toBe("desktop");
    await navigation.getByRole("link", { name: "空间", exact: true }).click();
    await expect(remote.getByRole("heading", { name: "项目就是目录", exact: true })).toBeVisible();
    await expect(navigation.getByRole("link", { name: "团队", exact: true })).toBeVisible();
    await expect(navigation.getByRole("link", { name: "笔记", exact: true })).toBeVisible();
    await expect(navigation.getByRole("link", { name: "架构", exact: true })).toBeVisible();
    await remote.goto(`${baseURL}/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&surface=desktop`);
    await expect(remote.getByRole("navigation", { name: "项目页面" })).toBeVisible();
    await expect(remote.getByRole("navigation", { name: "项目页面" }).getByRole("link")).toHaveText(["概况", "内容", "工作"]);
    const directory = remote.locator("#project-directory-panel");
    const directoryTrigger = remote.getByRole("button", { name: "项目目录", exact: true });
    await expect(directoryTrigger).toBeVisible();
    await expect(directory).toBeHidden();
    const focusedWidth = (await remote.locator(".oc-project-main").boundingBox())?.width;
    await directoryTrigger.click();
    await expect(directory).toBeVisible();
    const browsingWidth = (await remote.locator(".oc-project-main").boundingBox())?.width;
    if (!focusedWidth || !browsingWidth) throw new Error("Both project layout states must have measurable content bounds.");
    expect(focusedWidth - browsingWidth).toBeGreaterThanOrEqual(200);
    await directory.getByRole("button", { name: "关闭项目目录", exact: true }).click();
    await expect(directory).toBeHidden();
    await expect(directoryTrigger).toBeFocused();
    await navigation.getByRole("link", { name: "系统", exact: true }).click();
    for (const label of ["接入与权限", "信息集成", "健康", "基础设施"]) {
      await expect(navigation.getByRole("link", { name: label, exact: true })).toBeVisible();
    }
    const selected = remote.url();
    await remote.getByRole("link", { name: "连接设置", exact: true }).click({ noWaitAfter: true });
    await expect(local.locator("#local-content")).toBeVisible();
    await local.locator("#workspace-nav").click();
    await expect(remote).toHaveURL(selected);
    await remote.reload();
    await expect(remote.getByRole("navigation", { name: "业务导航" })).toBeVisible();
    expect(new URL(remote.url()).searchParams.get("surface")).toBe("desktop");
    const viewBounds = await app.evaluate(({ BrowserWindow }) => {
      const host = BrowserWindow.getAllWindows()[0];
      return { size: host.getContentSize(), views: host.contentView.children.map((view) => view.getBounds()) };
    });
    expect(viewBounds.views[0]).toEqual({ x: 0, y: 48, width: viewBounds.size[0], height: viewBounds.size[1] - 48 });
    await remote.screenshot({ path: info.outputPath("full-desktop-workspace.png"), fullPage: true });
    await remote.getByRole("button", { name: /builder@example.com account menu/ }).click();
    await expect(remote.getByRole("link", { name: /账户|Account/ }).filter({ hasText: /设置|settings|方案/ }).first())
      .toHaveAttribute("href", "contextoctopus://account");
    await remote.keyboard.press("Escape");
    await local.locator("#view-back").click();
    await expect(remote.getByRole("navigation", { name: "业务导航" })).toBeVisible();
    expect(new URL(remote.url()).searchParams.get("surface")).toBe("desktop");
    await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setContentSize(900, 640));
    await expect.poll(() => remote.evaluate(() => innerWidth)).toBe(900);
    expect(await remote.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setContentSize(1360, 940));
    await navigation.getByRole("link", { name: "消息", exact: true }).click();
    await expect(remote.getByRole("heading", { level: 1, name: "待我处理" })).toBeVisible();
    await remote.screenshot({ path: info.outputPath("oc-desktop-workspace.png") });
  } finally { await app.close(); }
});
