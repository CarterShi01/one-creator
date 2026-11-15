import { expect, test } from "@playwright/test";
import {
  mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi,
  mockProbeApi, mockReportedAutomationApi,
} from "./fixtures";

// Browser and Mobile Next keep Web Push enrollment; the desktop client never shows it
// (see frontend/client/ui-contract/desktop-workspace.spec.ts).
test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9AgentApi(page);
});

for (const presentation of [
  { name: "browser", path: "/cockpit?v=automation&automation_view=messages", width: 1440 },
  { name: "mobile browser", path: "/cockpit?v=automation&automation_view=messages", width: 390 },
  { name: "Mobile Next", path: "/m", width: 390 },
]) {
  test(`${presentation.name} Messages retains browser Push enrollment`, async ({ page }) => {
    await page.setViewportSize({ width: presentation.width, height: 844 });
    await page.goto(presentation.path, { waitUntil: "domcontentloaded" });
    await expect(page.getByText("决定是否调整动态规划训练配比").first()).toBeVisible();
    await expect(page.getByLabel("手机通知")).toBeVisible();
    // The fixture server has no Web Push key: say so plainly and offer no dead button.
    await expect(page.getByLabel("手机通知")).toContainText("这个 OC 还没有启用手机通知");
    await expect(page.getByLabel("手机通知").getByRole("button")).toHaveCount(0);
  });
}
