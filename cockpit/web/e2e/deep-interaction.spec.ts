import { expect, test } from "@playwright/test";

test("Today presents direction before triage and preserves the full message workbench", async ({ page }) => {
  await page.goto("/?v=home");

  const orientation = page.getByRole("region", { name: "今日方向与状态" });
  await expect(orientation.getByText("建立可复用的算法解题能力", { exact: true })).toBeVisible();
  await expect(orientation.locator("li").filter({ hasText: "完成数组/字符串模式训练" })).toBeVisible();
  await expect(orientation.getByRole("button", { name: /需要你判断/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "待你处理" })).toBeVisible();

  await orientation.getByRole("button", { name: /需要你判断/ }).click();
  await expect(page).toHaveURL(/act=decide/);
  await expect(page.getByRole("button", { name: "等我拍板 0" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("此刻无需你处理")).toBeVisible();
});

test("algorithm_practice traverses strategy, intent, memory, project Tasks and runtime", async ({ page }) => {
  test.setTimeout(60_000);
  await page.goto("/?v=map&kind=projects&obj=project%3Aalgorithm_practice");

  await expect(page.getByRole("heading", { level: 1, name: "算法练习" })).toBeVisible();
  await expect(page.getByLabel("项目上下文").getByText("认知成长", { exact: true })).toBeVisible();
  await expect(page.getByLabel("项目上下文").getByText(/裁决 1 条未验证前提/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "当前工作" })).toBeVisible();
  await expect(page.getByRole("link", { name: /algorithm_practice\/_work/ })).toBeVisible();

  await page.getByRole("tab", { name: /意图/ }).click();
  await expect(page).toHaveURL(/ptab=intent/);
  const intentTree = page.getByRole("treegrid", { name: "项目意图树" });
  await expect(intentTree.getByRole("row", { name: /形成可复用、可解释的算法解题能力/ })).toBeVisible();
  await intentTree.getByRole("row", { name: /形成可复用、可解释的算法解题能力/ }).click();
  await expect(page.getByText(/每次练习必须留下可以迁移到下一道题/)).toBeVisible();

  await page.getByRole("tab", { name: /记忆/ }).click();
  await expect(page.getByText(/把零散刷题转成可复用的解题系统/)).toBeVisible();

  await page.getByRole("tab", { name: "任务" }).click();
  await expect(page.getByText("完成数组与字符串模式训练", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /验证 DP 状态设计瓶颈/ }).click();
  const blockedTask = page.getByLabel("Task 105");
  await expect(blockedTask.getByRole("heading", { name: "验证 DP 状态设计瓶颈" })).toBeVisible();
  await blockedTask.getByRole("button", { name: "打开依赖 #103" }).click();
  await expect(page).toHaveURL(/task=103/);
  await expect(page.getByLabel("Task 103").getByRole("heading", { name: "完成数组与字符串模式训练" })).toBeVisible();

  await page.goto("/?v=workbench&workbench=center");
  await expect(page.getByText("Local Codex Runner", { exact: true })).toBeVisible();
  await expect(page.getByText("数组与字符串模式训练", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: /algorithm_practice #103/ })).toBeVisible();
});
