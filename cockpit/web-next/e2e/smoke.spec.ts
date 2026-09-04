import { expect, test } from "@playwright/test";
import { m5SpacePageFixture, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
});

test("M1 probe verifies bundle, API, principal and Legacy isolation", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });

  await page.goto("/milestones/m1");

  await expect(page.getByRole("heading", { level: 1, name: "新座舱已经独立点亮。" })).toBeVisible();
  await expect(page.getByText("已连接 · OC App facade")).toBeVisible();
  await expect(page.getByText("founder:e2e")).toBeVisible();
  await expect(page.getByText("通过", { exact: true })).toHaveCount(5);
  await expect(page.getByRole("link", { name: /打开现有 Cockpit/ })).toHaveAttribute(
    "href",
    "https://oc.enjoyapier.cloud",
  );
  await expect(page.getByRole("link", { name: "查看 M3 界面骨架" })).toHaveAttribute("href", "/milestones/m3");
  expect(consoleErrors).toEqual([]);
});

test("M6 shell exposes all six destinations and preserves browser history", async ({ page }) => {
  await page.goto("/");
  const global = page.getByRole("navigation", { name: "全局导航" });
  for (const label of ["今日", "助理", "工作台", "空间", "知识", "系统"]) {
    await expect(global.getByRole("link", { name: new RegExp(label) })).toBeVisible();
  }
  await expect(page.getByRole("heading", { level: 1, name: "先解除算法训练的真实瓶颈" })).toBeVisible();
  await global.getByRole("link", { name: /空间/ }).click();
  await expect(page).toHaveURL(/\?v=map&kind=projects$/);
  await expect(page.getByRole("heading", { level: 1, name: "项目" })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { level: 1, name: "先解除算法训练的真实瓶颈" })).toBeVisible();
});

test("M6 Today filters, locates and records a triage decision", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("决定是否调整动态规划训练配比").first()).toBeVisible();
  await page.getByRole("button", { name: /决定是否调整动态规划训练配比/ }).click();
  await expect(page).toHaveURL(/msg=decision-dp/);
  await page.getByRole("button", { name: "完成判断" }).click();
  await expect(page.getByRole("button", { name: "撤销完成" })).toBeVisible();
  await page.getByLabel("类型").selectOption("infra");
  await expect(page).toHaveURL(/f=infra/);
  await expect(page.getByText("一台 Runner 的新鲜度未知").first()).toBeVisible();
});

test("M6 Knowledge retrieves indexed memory and raw notebook bodies on demand", async ({ page }) => {
  await page.goto("/?v=memory");
  await page.getByRole("button", { name: /algorithm_practice/ }).click();
  await expect(page).toHaveURL(/doc=memory%3A%2F%2Fproject%2Falgorithm_practice/);
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();
  await page.getByRole("navigation", { name: "知识来源" }).getByRole("link", { name: "笔记" }).click();
  await page.getByRole("button", { name: /dp-review.md/ }).click();
  await expect(page.getByText("原始复盘：先写状态含义，再推转移。")).toBeVisible();
});

test("M6 System issues one-time admission, browses Desk and distinguishes health states", async ({ page }) => {
  await page.goto("/?v=onboarding");
  await expect(page.getByRole("heading", { level: 1, name: "机器连接" })).toBeVisible();
  await page.getByLabel("机器名").fill("runner-02");
  await page.getByRole("button", { name: "签发连接命令" }).click();
  await expect(page.getByText("ONE-TIME SECRET · runner-02")).toBeVisible();
  await expect(page.getByText(/fixture-secret/)).toBeVisible();

  await page.goto("/?v=onboarding&system=files&desk_path=inbox");
  await page.getByRole("button", { name: "brief.txt 42 B" }).click();
  await expect(page.getByText("Desk 原文：这是按需读取的工作文件。")).toBeVisible();

  await page.goto("/?v=onboarding&system=health");
  await expect(page.getByText("runner authority unreachable").first()).toBeVisible();
  await expect(page.getByText("Storage 收据已陈旧，不能当作实时健康。")).toBeVisible();
  await page.getByRole("button", { name: /beijing/ }).click();
  await expect(page.getByRole("article").getByText("mount_ok=true · usage_percent=94")).toBeVisible();
});

test("M6 Knowledge and Desk preserve 390px list-to-reader navigation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?v=memory&knowledge=notebook");
  await page.getByRole("button", { name: /dp-review.md/ }).click();
  await expect(page.getByText("原始复盘：先写状态含义，再推转移。")).toBeVisible();
  await page.getByRole("button", { name: "← 返回索引" }).click();
  await expect(page.getByLabel("查找人的笔记")).toBeVisible();
  await page.goto("/?v=onboarding&system=files&desk_path=inbox%2Fbrief.txt");
  await expect(page.getByText("Desk 原文：这是按需读取的工作文件。")).toBeVisible();
  await page.getByRole("button", { name: "← 返回目录" }).click();
  await expect(page.getByRole("button", { name: "brief.txt 42 B" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("pending surfaces keep a subordinate migration handoff", async ({ page }) => {
  await page.goto("/?v=assistant&assistant=automation#detail");
  const handoff = page.getByRole("link", { name: "在现有 Cockpit 中继续" });
  await expect(handoff).toHaveAttribute(
    "href",
    "https://oc.enjoyapier.cloud/?v=assistant&assistant=automation#detail",
  );
});

test("M5 completes the Project materials and execution reading journey", async ({ page }) => {
  await page.goto("/?v=map&kind=projects");
  await page.getByRole("link", { name: /algorithm_practice/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(page.getByText("DP 状态定义仍是当前训练瓶颈").first()).toBeVisible();

  await page.getByRole("navigation", { name: "项目材料" }).getByRole("link", { name: "意图" }).click();
  await page.getByRole("button", { name: /瓶颈主要发生在状态定义/ }).click();
  await expect(page.getByText("记录状态选择、转移推导、实现和调试四段耗时。")).toBeVisible();

  await page.getByRole("navigation", { name: "项目材料" }).getByRole("link", { name: "记忆" }).click();
  await expect(page.getByText("三次卡顿都发生在状态定义阶段。")).toBeVisible();

  await page.getByRole("navigation", { name: "项目材料" }).getByRole("link", { name: "任务" }).click();
  await page.getByRole("button", { name: /DP 状态定义复盘/ }).click();
  await expect(page.getByText("1", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "人工接管" })).toBeVisible();
});

test("M5 intent index keeps a 1000-node authority graph responsive", async ({ page }) => {
  const large = structuredClone(m5SpacePageFixture);
  const project = large.projects[0]!.projects[0]!;
  project.project_intent.nodes = Array.from({ length: 1000 }, (_, index) => ({
    ref: `project-intent://algorithm_practice/assumption-${index + 1}`,
    kind: "assumption" as const, state: "proposed" as const, title: `验证前提 ${index + 1}`, truth: "unknown" as const,
  }));
  project.project_intent.edges = [];
  project.project_intent.root_intents = [project.project_intent.nodes[0]!.ref];
  await page.route("**/api/space/project/algorithm_practice", (route) => route.fulfill({
    contentType: "application/json", body: JSON.stringify({ ...large, messages: [] }),
  }));
  const started = Date.now();
  await page.goto("/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=intent");
  await expect(page.locator(".oc-m5-intent-graph > button")).toHaveCount(200);
  await expect(page.getByText("已载入 200 / 1000 节点")).toBeVisible();
  expect(Date.now() - started).toBeLessThan(5000);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("M4 mobile shell opens a focused context navigator", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?v=map&kind=projects");
  await expect(page.getByRole("heading", { name: "项目" })).toBeVisible();
  await page.getByRole("button", { name: "打开上下文导航" }).click();
  const dialog = page.getByRole("dialog", { name: "上下文导航" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("link", { name: /目标/ }).click();
  await expect(page).toHaveURL(/\?v=map&kind=goals$/);
  await expect(dialog).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("M4 admission gate distinguishes logged-out from connection failure", async ({ page }) => {
  await page.unroute("**/api/me");
  await page.route("**/api/me", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({ login_required: true, authed: false, user: null, principal: null }),
  }));
  await page.goto("/?v=map&kind=projects");
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "进入 Cockpit" })).toBeVisible();
  await expect(page.getByLabel("用户名")).toBeFocused();

  await page.unroute("**/api/me");
  await page.route("**/api/me", (route) => route.fulfill({ status: 503, contentType: "application/json", body: "{}" }));
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "无法确认当前会话" })).toBeVisible();
  await expect(page.getByText("这是连接故障，不是“未登录”")).toBeVisible();
});

test("M3 milestone preview is publicly navigable and responsive", async ({ page }) => {
  await page.goto("/milestones/m3");
  await expect(page.getByRole("heading", { level: 1, name: "algorithm_practice" })).toBeVisible();
  await expect(page.getByText("状态定义不是知识点，是当前训练瓶颈。")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("SPA fallback and query survive a direct non-root URL", async ({ page }) => {
  await page.goto("/non-existent-spa-route?x=1");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("先解除算法训练的真实瓶颈");
  await expect(page).toHaveURL(/\/non-existent-spa-route$/);
});

test("390px layout remains usable and keyboard focus is visible", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/milestones/m1");
  await expect(page.getByRole("main")).toBeVisible();

  const legacy = page.getByRole("link", { name: /打开现有 Cockpit/ });
  const box = await legacy.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.height).toBeGreaterThanOrEqual(44);

  await page.keyboard.press("Tab");
  const focused = page.locator(":focus-visible");
  await expect(focused).toHaveCount(1);
  expect(await focused.evaluate((element) => getComputedStyle(element).outlineStyle)).not.toBe("none");
});
