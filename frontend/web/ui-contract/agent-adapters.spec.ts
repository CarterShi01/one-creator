import { expect, test } from "@playwright/test";
import { mockDispatchApi, mockM5Api, mockProbeApi } from "./fixtures";

test("the Agent setup drawer hands over one instruction and no launcher or Host commands", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockDispatchApi(page);
  const retired: string[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (/^\/v1\/(hands|runtime-center|automation)\b/.test(path)) retired.push(path);
  });
  await page.goto("/cockpit?v=agent&agent_view=connections");
  await page.getByRole("button", { name: "＋ 接入 Agent" }).click();
  const drawer = page.getByRole("complementary", { name: "接入 Agent" });
  await expect(drawer.getByRole("button", { name: "复制给 Agent", exact: true })).toBeVisible();
  await expect(drawer).toContainText("register-agent");
  await expect(drawer.locator("ol > li")).toHaveCount(4);
  await expect(drawer).toContainText("创建定时任务或安装钩子前会先问你");
  await expect(drawer.locator("code")).toHaveCount(1);
  await expect(drawer).not.toContainText(/oc agent|--managed|--background|常驻 Agent 适配|Provider Host/);
  expect(retired).toEqual([]);
});
