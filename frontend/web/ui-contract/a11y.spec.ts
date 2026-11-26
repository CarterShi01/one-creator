import { expect, test } from "@playwright/test";
import axe from "axe-core";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockReportedAutomationApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9AgentApi(page);
  await page.route("**/v1/account/device-authorizations/ABCD-EFGH", (route) => route.fulfill({ json: {
    ok: true, user_code: "ABCD-EFGH", agent: "pi", machine_ref: "machine://singapore-2",
    machine_label: "Singapore 2", expires_at: "2026-09-05T12:10:00Z", state: "pending",
  } }));
});

for (const viewport of [
  { name: "desktop", width: 1440, height: 960 },
  { name: "mobile", width: 390, height: 844 },
]) {
  for (const scenario of [
    { name: "Home is Projects", path: "/", readyText: "algorithm_practice" },
    { name: "Automation messages", path: "/cockpit?v=automation&automation_view=messages", readyText: "决定是否调整动态规划训练配比" },
    { name: "Automation message detail", path: "/cockpit?v=automation&automation_view=messages&msg=msg_0123456789abcdef01234567", readyText: "处理经过" },
    { name: "Automation router", path: "/cockpit?v=automation", readyText: "选一个 Agent" },
    { name: "machine link", path: "/link?request=ABCD-EFGH", readyText: "允许连接这台机器？" },
    { name: "M5 project", path: "/cockpit?v=projects&obj=project%3Aalgorithm_practice", readyText: "建立可复盘的算法训练闭环。" },
    { name: "M5 project work", path: "/cockpit?v=work&project=algorithm_practice", readyText: "DP 状态定义复盘" },
    { name: "M5 project DAG", path: "/cockpit?v=work&work_view=dag&project=algorithm_practice&task=305&sel=305", readyText: "这是最后一步" },
    { name: "Project Content", path: "/cockpit?v=projects&obj=project%3Aalgorithm_practice&path=resources&doc=project%3A%2F%2Falgorithm_practice%2Fcontext%2Fresources%2Fmemory.md", readyText: "三次卡顿都发生在状态定义阶段。" },
    { name: "Agent connections", path: "/cockpit?v=agent", readyText: "个 Agent 连着你的 OC" },
    { name: "Agent allowed access", path: "/cockpit?v=agent&agent_view=connect", readyText: "已允许" },
    { name: "M6 health", path: "/cockpit?v=system&system=health", readyText: "事实台账" },
    { name: "Automation schedules", path: "/cockpit?v=automation&automation_view=schedules", readyText: "每日复盘" },
    { name: "M8 Team directory", path: "/cockpit?v=team", readyText: "个内置" },
    { name: "M8 Team Object", path: "/cockpit?v=team&obj=role%3Aarchitect", readyText: "约束系统边界。" },
    { name: "M8 Architecture", path: "/cockpit?v=system&system=architecture", readyText: "Role 架构与运行边界" },
    { name: "Automation running", path: "/cockpit?v=automation&automation_view=running", readyText: "algorithm_practice · 任务 #305" },
    { name: "Task lease", path: "/cockpit?v=work&work_view=dag&project=algorithm_practice&task=305&sel=305", readyText: "先复盘哪一道题？" },
  ]) {
    test(`${viewport.name} ${scenario.name} has no critical or serious axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await page.goto(scenario.path);
      await expect(page.getByText(scenario.readyText).filter({ visible: true }).first()).toBeVisible({ timeout: 15_000 });
      await page.addScriptTag({ content: axe.source });
      const results = await page.evaluate(async () => {
        const runner = (window as unknown as {
          axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> };
        }).axe;
        return runner.run();
      });
      expect(results.violations.filter((item) => item.impact === "critical" || item.impact === "serious")).toEqual([]);
    });
  }
}

test("mobile Mobile Next messages has no critical or serious axe violations", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/m");
  await expect(page.getByRole("heading", { level: 1, name: "等你" })).toBeVisible();
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async () => {
    const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> } }).axe;
    return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious");
  });
  expect(violations).toEqual([]);
});

test("Task lease stop confirmation has no critical or serious axe violations", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/cockpit?v=work&work_view=dag&project=algorithm_practice&task=305&sel=305");
  await page.getByRole("toolbar", { name: "功能区" }).getByRole("button", { name: "停止", exact: true }).click();
  await expect(page.getByRole("alertdialog", { name: "停止这次执行？" })).toBeVisible();
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async () => {
    const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> } }).axe;
    return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious");
  });
  expect(violations).toEqual([]);
});

test("mobile M10 More sheet has no critical or serious axe violations", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "更多" }).click();
  await expect(page.getByRole("dialog", { name: "更多产品入口" })).toBeVisible();
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async () => {
    const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> } }).axe;
    return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious");
  });
  expect(violations).toEqual([]);
});

test("resource pages: card wall, explorer, ribbon and its variant menu have no critical or serious axe violations", async ({ page }) => {
  test.slow();
  await page.setViewportSize({ width: 1440, height: 960 });
  const scan = async () => {
    await page.addScriptTag({ content: axe.source });
    return page.evaluate(async () => {
      const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null; nodes: Array<{ target: string[] }> }> }> } }).axe;
      return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious")
        .map((item) => ({ id: item.id, nodes: item.nodes.slice(0, 3).map((node) => node.target.join(" ")) }));
    });
  };
  for (const href of ["/cockpit?v=projects", "/cockpit?v=projects&obj=project%3Aalgorithm_practice", "/cockpit?v=agent&agent_view=connect", "/cockpit?v=work&task=305"]) {
    await page.goto(href);
    // 接入 Agent is a modal dialog: the page under it, ribbon included, is inert while it is open.
    if (href.includes("agent_view=connect")) await expect(page.getByRole("dialog", { name: "接入 Agent" })).toContainText("在浏览器确认");
    else await expect(page.getByRole("toolbar", { name: "功能区" })).toBeVisible();
    await expect(page.locator(".oc-skeleton")).toHaveCount(0);
    expect(await scan(), href).toEqual([]);
  }
  await page.goto("/cockpit?v=team");
  await page.getByRole("toolbar", { name: "功能区" }).getByRole("button", { name: "整理团队：选择做法" }).click();
  await expect(page.getByRole("menu")).toBeVisible();
  expect(await scan(), "variant menu").toEqual([]);
});
