import { expect, test } from "@playwright/test";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "../../web/ui-contract/fixtures";

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await page.route("**/v1/actions", (route) => route.fulfill({ json: { schema: "oc.actions/1", actions: [] } }));
});

test("the shared palette finds bounded owner content rather than navigation labels only", async ({ page }) => {
  const searchRequests: string[] = [];
  await page.route("**/v1/project-resources/search?**", (route) => {
    searchRequests.push(route.request().url());
    return route.fulfill({ json: {
      query: "界面资料", mode: "semantic", count: 1,
      hits: [{ ref: "project://one-creator/context/resources/memo.md", name: "界面资料",
        project: "one-creator", scope: "project-resource", score: .9, snippet: "用于内容搜索验证。" }],
    } });
  });
  await page.goto("/cockpit");
  await page.keyboard.press("Control+k");
  const palette = page.getByRole("dialog", { name: "前往工作面" });
  await palette.getByRole("combobox").fill("界面资料");
  const result = palette.getByRole("option", { name: "界面资料 项目资料", exact: true });
  await expect(result).toBeVisible();
  expect(new URL(searchRequests[0]!).searchParams.has("project")).toBe(false);
  expect(new URL(searchRequests[0]!).searchParams.get("limit")).toBe("20");
  await result.click();
  await expect(palette).toHaveCount(0);
  await expect(page).toHaveURL(/doc=project%3A%2F%2Fone-creator/);
});

test("a surface registers and unregisters its own command", async ({ page }) => {
  await page.goto("/cockpit?v=work");
  await expect(page.getByRole("toolbar", { name: "功能区" }).getByRole("button", { name: "新建任务", exact: true })).toBeVisible();
  await page.keyboard.press("Control+k");
  const palette = page.getByRole("dialog", { name: "前往工作面" });
  await palette.getByRole("combobox").fill("新建任务");
  await expect(palette.getByRole("option", { name: /^新建任务/ })).toHaveCount(1);
  await palette.getByRole("option", { name: /^新建任务/ }).click();
  await expect(page.getByRole("dialog", { name: "新建任务" }).getByRole("button", { name: "取消", exact: true })).toBeVisible();
  await page.getByRole("dialog", { name: "新建任务" }).getByRole("button", { name: "取消", exact: true }).click();
  await page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "自动化", exact: true }).click();
  await page.keyboard.press("Control+k");
  await palette.getByRole("combobox").fill("新建任务");
  await expect(palette.getByRole("option", { name: /^新建任务/ })).toHaveCount(0);
});
