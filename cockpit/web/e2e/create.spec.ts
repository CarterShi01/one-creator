import { expect, test } from "@playwright/test";

test("项目表单经 create-only wrapper 复用既有 project intent", async ({
  page,
}) => {
  let submitted: Record<string, unknown> | null = null;
  await page.route("**/api/projects", async (route) => {
    submitted = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: "it-project-create",
        slug: "context-lab",
        state: "applied",
      }),
    });
  });

  await page.goto("/?v=map&kind=projects");
  await page.getByRole("button", { name: "新建项目" }).click();
  await expect(page.getByRole("dialog", { name: "新建项目" })).toBeVisible();
  await expect(
    page.getByText("项目是目标、Task、知识与资源的长期上下文 · 默认私域"),
  ).toBeVisible();
  await page.getByLabel("项目标识（slug）").fill("context-lab");
  await page.getByLabel("名称").fill("Context Lab");
  await page
    .getByLabel("这个项目负责什么")
    .fill("验证新的上下文编译方法并沉淀可复用证据。");
  await page.getByRole("button", { name: "创建项目" }).click();

  await expect(page.getByText("项目 context-lab 已创建")).toBeVisible();
  expect(submitted).toMatchObject({
    slug: "context-lab",
    title: "Context Lab",
    content: "验证新的上下文编译方法并沉淀可复用证据。",
    category: "lab",
  });
  expect(submitted).not.toHaveProperty("exposure");
  expect(submitted).not.toHaveProperty("substrate");
});
