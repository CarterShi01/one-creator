import { expect, test } from "@playwright/test";
import {
  mockHomeApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9WorkbenchApi,
  mockProbeApi, mockReportedAutomationApi,
} from "./fixtures";

// Browser and Mobile Next keep Web Push enrollment; the desktop client never shows it
// (see cockpit/desktop/ui-contract/desktop-workspace.spec.ts).
test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9WorkbenchApi(page);
});

for (const presentation of [
  { name: "browser", path: "/cockpit", width: 1440 },
  { name: "mobile browser", path: "/cockpit", width: 390 },
  { name: "Mobile Next", path: "/m", width: 390 },
]) {
  test(`${presentation.name} Messages retains browser Push enrollment`, async ({ page }) => {
    await page.setViewportSize({ width: presentation.width, height: 844 });
    await page.goto(presentation.path, { waitUntil: "domcontentloaded" });
    await expect(page.getByText("决定是否调整动态规划训练配比").first()).toBeVisible();
    await expect(page.getByLabel("手机通知")).toBeVisible();
    await expect(page.getByRole("button", { name: "在这台 iPhone 开启通知" })).toBeVisible();
  });
}
