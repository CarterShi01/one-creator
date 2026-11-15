import { expect, test } from "@playwright/test";
import {
  mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi,
} from "../../web/ui-contract/fixtures";

for (const scenario of [
  { name: "消息", href: "/cockpit?v=automation&automation_view=messages", surface: "automation.messages", content: "决定是否调整动态规划训练配比" },
  { name: "项目", href: "/cockpit?v=projects&obj=project%3Aalgorithm_practice", surface: "projects.overview", content: "建立可复盘的算法训练闭环。" },
  { name: "工作", href: "/cockpit?v=work&project=algorithm_practice", surface: "work.board", content: "DP 状态定义复盘" },
]) {
  test(`cold-start API baseline: ${scenario.name}`, async ({ page }, info) => {
    test.skip(info.project.name !== "cold-start-production", "Run test:cold-start against the production bundle, not StrictMode development.");
    await mockProbeApi(page);
    await mockM5Api(page);
    await mockM6TodayApi(page);
    await mockM6KnowledgeSystemApi(page);
    const counts = new Map<string, number>();
    page.on("request", (request) => {
      const path = new URL(request.url()).pathname;
      if (path.startsWith("/v1/")) counts.set(path, (counts.get(path) ?? 0) + 1);
    });
    await page.goto(scenario.href);
    const surface = page.locator(`[data-workspace-surface="${scenario.surface}"]`);
    await expect(surface).toBeVisible();
    await expect(surface).toContainText(scenario.content);
    // Measure the initial settled load, before any 10-15 second polling cycle.
    await page.waitForLoadState("networkidle");
    const total = [...counts.values()].reduce((sum, count) => sum + count, 0);
    expect(total).toBeGreaterThan(0);
    console.info(JSON.stringify({ baseline: scenario.name, total, requests: Object.fromEntries([...counts].sort()) }));
  });
}
