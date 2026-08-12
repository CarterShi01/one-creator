import { expect, test } from "@playwright/test";

test("任务页内表单创建 Brain 工作项", async ({ page }) => {
  let submitted: Record<string, unknown> | null = null;
  await page.route("**/api/work-items", async (route) => {
    submitted = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        id: "wi_opaque_created",
        business_status: "active",
      }),
    });
  });

  await page.goto("/?v=runs");
  await page.getByRole("button", { name: "新建工作项" }).click();
  const dialog = page.getByRole("dialog", { name: "新建工作项" });
  await expect(dialog).toBeVisible();
  // the page has already answered "what kind of object" — the dialog
  // must never show an object-type switcher again
  await expect(page.getByRole("radiogroup", { name: "创建对象" })).toHaveCount(0);
  await expect(
    page.getByText("WorkItem 业务承诺 · Backlog root Card · Project × WorkItem Context"),
  ).toBeVisible();
  await dialog.getByLabel("标题", { exact: true }).fill("建立 WorkItem 创建面");
  await dialog
    .getByRole("textbox", { name: "目标" })
    .fill("让 founder 能从 Cockpit 创建粗粒度工作项。");
  await dialog
    .getByLabel(/成功判据/)
    .fill("Brain 返回 opaque WorkItem ID\n幂等绑定 Backlog root Card");
  await page.getByRole("button", { name: "确认创建" }).click();

  await expect(
    page.getByText("工作项 wi_opaque_created 已创建"),
  ).toBeVisible();
  expect(submitted).toMatchObject({
    title: "建立 WorkItem 创建面",
    objective: "让 founder 能从 Cockpit 创建粗粒度工作项。",
    success_criteria: ["Brain 返回 opaque WorkItem ID", "幂等绑定 Backlog root Card"],
    labels: { kind: "feature", source: "founder", horizon: "this-cycle" },
    execution_policy: {
      coordinator_role_ref: expect.any(String),
      required_role_refs: [],
      preferred_hand_refs: [],
      workflow_ref: null,
    },
  });
  expect(submitted).not.toHaveProperty("assigned_agent_ref");
});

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
    page.getByText("Project 声明 · project_upsert · 默认 private"),
  ).toBeVisible();
  await page.getByLabel("Slug").fill("context-lab");
  await page.getByLabel("名称").fill("Context Lab");
  await page
    .getByLabel("项目路由描述")
    .fill("验证新的上下文编译方法并沉淀可复用证据。");
  await page.getByRole("button", { name: "确认创建" }).click();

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
