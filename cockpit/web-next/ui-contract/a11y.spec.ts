import { expect, test } from "@playwright/test";
import axe from "axe-core";
import { mockEmptyHome, mockHomeApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockReportedAutomationApi, mockM8OperationsApi, mockM9WorkbenchApi, mockProbeApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9WorkbenchApi(page);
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
    { name: "Account settings", path: "/account", readyText: "Account & settings" },
    { name: "M6 Today", path: "/", readyText: "决定是否调整动态规划训练配比" },
    { name: "probe", path: "/milestones/m1", readyText: "已连接 · OC App facade" },
    { name: "machine link", path: "/link?request=ABCD-EFGH", readyText: "允许连接这台机器？" },
    { name: "M5 project", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice", readyText: "建立可复盘的算法训练闭环。" },
    { name: "M5 project work", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work", readyText: "DP 状态定义复盘" },
    { name: "M5 project DAG", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&work_view=dag&task=305", readyText: "执行 TASK #305 · 最终集成" },
    { name: "Project Content", path: "/cockpit?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=content", readyText: "项目资料" },
    { name: "Notebook", path: "/cockpit?v=notebook&notebook=source", readyText: "人的笔记" },
    { name: "Agent connections", path: "/cockpit?v=agent&agent_view=connections", readyText: "Agent 与连接" },
    { name: "M6 program access", path: "/cockpit?v=onboarding&connection_view=programs", readyText: "外部程序凭据" },
    { name: "M6 health", path: "/cockpit?v=onboarding&system=health", readyText: "数据源健康" },
    { name: "M6 connection diagnosis", path: "/cockpit?v=onboarding&system=health&health_view=connections", readyText: "连接诊断" },
    { name: "generic Provider observations", path: "/cockpit?v=chat", readyText: "此处只展示 Provider 上报事实，不接管原生会话。" },
    { name: "Agent scheduled automation", path: "/cockpit?v=agent&agent_view=automation&automation_view=schedules", readyText: "每日复盘" },
    { name: "M6 Information integrations", path: "/cockpit?v=onboarding&system=integrations", readyText: "这里展示常驻 Agent 能提供的系统能力和外部连接；业务信息仍由 Information 管理。" },
    { name: "M8 Team directory", path: "/cockpit?v=map&kind=team", readyText: "2 / 2 Roles" },
    { name: "M8 Team Build", path: "/cockpit?v=map&kind=team&lens=build", readyText: "告诉团队，你希望它接下来会什么" },
    { name: "M8 Team Review", path: "/cockpit?v=map&kind=team&lens=review", readyText: "从候选判断到声明治理" },
    { name: "M8 Team Run", path: "/cockpit?v=map&kind=team&lens=run", readyText: "能力优化任务" },
    { name: "M8 Team Object", path: "/cockpit?v=map&kind=team&obj=role%3Aarchitect", readyText: "约束系统边界并审阅演进证据。" },
    { name: "M8 Infra", path: "/cockpit?v=onboarding&system=infra", readyText: "基础设施承重图" },
    { name: "M8 Architecture", path: "/cockpit?v=map&kind=architecture", readyText: "Role 架构与运行边界" },
    { name: "Agent Runtime Center", path: "/cockpit?v=agent", readyText: "DP 状态定义现场" },
    { name: "Agent project automation", path: "/cockpit?v=agent&agent_view=automation&project=algorithm_practice", readyText: "项目自动执行" },
    { name: "Agent Execution", path: "/cockpit?v=agent&agent_view=execution&session=session-m9&project=algorithm_practice&task=305", readyText: "algorithm_practice · Task #305" },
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
  await expect(page.getByRole("heading", { level: 1, name: "消息" })).toBeVisible();
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async () => {
    const runner = (window as unknown as { axe: { run: () => Promise<{ violations: Array<{ id: string; impact: string | null }> }> } }).axe;
    return (await runner.run()).violations.filter((item) => item.impact === "critical" || item.impact === "serious");
  });
  expect(violations).toEqual([]);
});

test("Agent Runtime Center start dialog has no critical or serious axe violations", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/cockpit?v=agent");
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
    await page.goto("/account?advanced=server");
    await page.getByRole("button", { name: "Choose Existing server" }).click();
    await expect(page.getByRole("heading", { name: "Install your private Workspace." })).toBeVisible();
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
    await page.getByRole("button", { name: "Manage components" }).click();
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
  test(`${viewport.name} Workspace claim has no critical or serious axe violations`, async ({ page }) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.goto("/console#claim=ABCD-EFGH");
    await expect(page.getByRole("heading", { name: "Connect this Workspace." })).toBeVisible();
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
