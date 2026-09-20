import { expect, test } from "@playwright/test";
import axe from "axe-core";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM7AssistantApi, mockM8OperationsApi, mockM9WorkbenchApi, mockProbeApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockM7AssistantApi(page);
  await mockM8OperationsApi(page);
  await mockM9WorkbenchApi(page);
  await page.route("**/api/device-authorizations/ABCD-EFGH", (route) => route.fulfill({ json: {
    ok: true, user_code: "ABCD-EFGH", agent: "pi", machine_ref: "machine://singapore-2",
    machine_label: "Singapore 2", expires_at: "2026-09-05T12:10:00Z", state: "pending",
  } }));
});

for (const viewport of [
  { name: "desktop", width: 1440, height: 960 },
  { name: "mobile", width: 390, height: 844 },
]) {
  for (const scenario of [
    { name: "M6 Today", path: "/", readyText: "决定是否调整动态规划训练配比" },
    { name: "probe", path: "/milestones/m1", readyText: "已连接 · OC App facade" },
    { name: "machine link", path: "/link?request=ABCD-EFGH", readyText: "允许连接这台机器？" },
    { name: "M3 preview", path: "/milestones/m3", readyText: "状态定义不是知识点，是当前训练瓶颈。" },
    { name: "M5 project", path: "/?v=map&kind=projects&obj=project%3Aalgorithm_practice", readyText: "建立可复盘的算法训练闭环。" },
    { name: "M5 task board", path: "/?v=map&kind=tasks", readyText: "任务看板" },
    { name: "M5 task DAG", path: "/?v=map&kind=tasks&task_view=dag&project=algorithm_practice&task=305", readyText: "任务 #305" },
    { name: "M6 memory", path: "/?v=map&kind=memory", readyText: "长期记忆" },
    { name: "M6 notebook", path: "/?v=memory&knowledge=notebook&notebook=source", readyText: "人的笔记" },
    { name: "M6 connections", path: "/?v=onboarding", readyText: "机器与 Agent" },
    { name: "M6 machine onboarding", path: "/?v=onboarding&connection_view=add", readyText: "让当前 Agent 接入 OC" },
    { name: "M6 program access", path: "/?v=onboarding&connection_view=programs", readyText: "外部程序凭据" },
    { name: "M6 files", path: "/?v=memory&knowledge=files", readyText: "在本目录查找" },
    { name: "M6 health", path: "/?v=onboarding&system=health", readyText: "数据源健康" },
    { name: "M6 connection diagnosis", path: "/?v=onboarding&system=health&health_view=connections", readyText: "连接诊断" },
    { name: "M7 Chat", path: "/?v=assistant&assistant_session=session-m7", readyText: "已有回答保留在原生 Session。" },
    { name: "M7 Automation", path: "/?v=assistant&assistant=automation", readyText: "每日复盘" },
    { name: "M7 Information capabilities", path: "/?v=assistant&assistant=capabilities", readyText: "外部事件接入" },
    { name: "M8 Team Panorama", path: "/?v=map&kind=team", readyText: "键盘可用 Team / Role 索引" },
    { name: "M8 Team Build", path: "/?v=map&kind=team&lens=build", readyText: "告诉团队，你希望它接下来会什么" },
    { name: "M8 Team Review", path: "/?v=map&kind=team&lens=review", readyText: "从推荐判断到声明治理" },
    { name: "M8 Team Run", path: "/?v=map&kind=team&lens=run", readyText: "历史 Session 学习" },
    { name: "M8 Team Object", path: "/?v=map&kind=team&obj=role%3Aarchitect", readyText: "约束系统边界并审阅演进证据。" },
    { name: "M8 Infra", path: "/?v=onboarding&system=infra", readyText: "基础设施承重图" },
    { name: "M8 Architecture", path: "/?v=map&kind=architecture", readyText: "Role 架构与运行边界" },
    { name: "M9 Runtime Center", path: "/?v=workbench&runtime_resource=runner-main", readyText: "Primary Runner" },
    { name: "M9 Execution", path: "/?v=workbench&workbench=execution&session=session-m9&project=algorithm_practice&task=305", readyText: "algorithm_practice · Task #305" },
  ]) {
    test(`${viewport.name} ${scenario.name} has no critical or serious axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await page.goto(scenario.path);
      await expect(page.getByText(scenario.readyText).filter({ visible: true }).first()).toBeVisible();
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

test("Workbench start dialog has no critical or serious axe violations", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/?v=workbench");
  await page.getByRole("button", { name: "开始新工作" }).click();
  await expect(page.getByRole("dialog", { name: "开始新工作" })).toBeVisible();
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
