import { expect, test } from "@playwright/test";
import axe from "axe-core";
import { mockEmptyHome, mockHomeApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM7AssistantApi, mockM8OperationsApi, mockM9WorkbenchApi, mockProbeApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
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
    { name: "official Console", path: "/console", readyText: "Continue where your Agents left off." },
    { name: "M6 Today", path: "/", readyText: "决定是否调整动态规划训练配比" },
    { name: "probe", path: "/milestones/m1", readyText: "已连接 · OC App facade" },
    { name: "machine link", path: "/link?request=ABCD-EFGH", readyText: "允许连接这台机器？" },
    { name: "M5 project", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice", readyText: "建立可复盘的算法训练闭环。" },
    { name: "M5 project work", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work", readyText: "DP 状态定义复盘" },
    { name: "M5 project DAG", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&work_view=dag&task=305", readyText: "执行 TASK #305 · 最终集成" },
    { name: "Project Content", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=content", readyText: "项目资料" },
    { name: "Notebook", path: "/cockpit?v=notebook&notebook=source", readyText: "人的笔记" },
    { name: "M6 connections", path: "/cockpit?v=onboarding", readyText: "机器与 Agent" },
    { name: "M6 machine onboarding", path: "/cockpit?v=onboarding&connection_view=add", readyText: "给 Agent 发一句话" },
    { name: "M6 program access", path: "/cockpit?v=onboarding&connection_view=programs", readyText: "外部程序凭据" },
    { name: "M6 health", path: "/cockpit?v=onboarding&system=health", readyText: "数据源健康" },
    { name: "M6 connection diagnosis", path: "/cockpit?v=onboarding&system=health&health_view=connections", readyText: "连接诊断" },
    { name: "M7 Chat", path: "/cockpit?v=chat&assistant_session=session-m7", readyText: "已有回答保留在原生 Session。" },
    { name: "M7 Automation", path: "/cockpit?v=automation", readyText: "每日复盘" },
    { name: "M6 Information integrations", path: "/cockpit?v=onboarding&system=integrations", readyText: "定时自动化" },
    { name: "M8 Team directory", path: "/cockpit?v=map&kind=team", readyText: "2 / 2 Roles" },
    { name: "M8 Team Build", path: "/cockpit?v=map&kind=team&lens=build", readyText: "告诉团队，你希望它接下来会什么" },
    { name: "M8 Team Review", path: "/cockpit?v=map&kind=team&lens=review", readyText: "从推荐判断到声明治理" },
    { name: "M8 Team Run", path: "/cockpit?v=map&kind=team&lens=run", readyText: "历史 Session 学习" },
    { name: "M8 Team Object", path: "/cockpit?v=map&kind=team&obj=role%3Aarchitect", readyText: "约束系统边界并审阅演进证据。" },
    { name: "M8 Infra", path: "/cockpit?v=onboarding&system=infra", readyText: "基础设施承重图" },
    { name: "M8 Architecture", path: "/cockpit?v=map&kind=architecture", readyText: "Role 架构与运行边界" },
    { name: "M9 Runtime Center", path: "/cockpit?v=workbench&runtime_resource=runner-main", readyText: "Primary Runner" },
    { name: "M9 Execution", path: "/cockpit?v=workbench&workbench=execution&session=session-m9&project=algorithm_practice&task=305", readyText: "algorithm_practice · Task #305" },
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

test("Workbench start dialog has no critical or serious axe violations", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/cockpit?v=workbench");
  await page.getByRole("button", { name: "开始新工作" }).click();
  await expect(page.getByRole("dialog", { name: "开始新工作" })).toBeVisible();
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async () => {
    const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> } }).axe;
    return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious");
  });
  expect(violations).toEqual([]);
});

for (const viewport of [
  { name: "desktop", width: 1440, height: 960 },
  { name: "mobile", width: 390, height: 844 },
]) {
  test(`${viewport.name} placement installation guide has no critical or serious axe violations`, async ({ page }) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await mockEmptyHome(page);
    await page.goto("/console");
    await page.getByRole("button", { name: /Choose/ }).first().click();
    await expect(page.getByRole("dialog", { name: "Install on this computer." })).toBeVisible();
    await page.addScriptTag({ content: axe.source });
    const violations = await page.evaluate(async () => {
      const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> } }).axe;
      return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious");
    });
    expect(violations).toEqual([]);
  });
}

for (const viewport of [
  { name: "desktop", width: 1440, height: 960 },
  { name: "mobile", width: 390, height: 844 },
]) {
  test(`${viewport.name} Component settings have no critical or serious axe violations`, async ({ page }) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.goto("/console");
    await page.getByRole("button", { name: "Manage" }).click();
    await expect(page.getByRole("dialog", { name: "Keep only what you use." })).toBeVisible();
    await page.addScriptTag({ content: axe.source });
    const violations = await page.evaluate(async () => {
      const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> } }).axe;
      return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious");
    });
    expect(violations).toEqual([]);
  });
}

for (const viewport of [
  { name: "desktop", width: 1440, height: 960 },
  { name: "mobile", width: 390, height: 844 },
]) {
  test(`${viewport.name} preview upgrade has no critical or serious axe violations`, async ({ page }) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.goto("/console");
    await page.getByRole("button", { name: "Explore Personal Pro" }).click();
    await expect(page.getByRole("dialog", { name: "Unlock deeper personal automation." })).toBeVisible();
    await page.addScriptTag({ content: axe.source });
    const violations = await page.evaluate(async () => {
      const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> } }).axe;
      return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious");
    });
    expect(violations).toEqual([]);
  });
}

for (const viewport of [
  { name: "desktop", width: 1440, height: 960 },
  { name: "mobile", width: 390, height: 844 },
]) {
  test(`${viewport.name} Cockpit claim has no critical or serious axe violations`, async ({ page }) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.goto("/console#claim=ABCD-EFGH");
    await expect(page.getByRole("heading", { name: "Link this Cockpit to your Account." })).toBeVisible();
    await page.addScriptTag({ content: axe.source });
    const violations = await page.evaluate(async () => {
      const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> } }).axe;
      return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious");
    });
    expect(violations).toEqual([]);
  });
}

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
