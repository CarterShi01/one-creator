import { expect, test } from "@playwright/test";

test("运行页内表单创建 Brain 工作项", async ({ page }) => {
  let submitted: Record<string, unknown> | null = null;
  await page.route("**/api/work-items", async (route) => {
    submitted = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({ id: "opaque-created-task", state: "TASK_STATE_SUBMITTED" }),
    });
  });

  await page.goto("/?v=runs");
  await page.getByRole("button", { name: "新建工作项" }).click();
  const dialog = page.getByRole("dialog", { name: "新建工作项" });
  await expect(dialog).toBeVisible();
  // 页面已经回答了"建哪类对象",弹窗里不得再出现对象切换器
  await expect(page.getByRole("radiogroup", { name: "创建对象" })).toHaveCount(0);
  await expect(page.getByText("Brain 工作项 · A2A Task · 无执行 backend")).toBeVisible();
  await dialog.getByLabel("标题", { exact: true }).fill("建立 WorkItem 创建面");
  await dialog.getByRole("textbox", { name: "目标" }).fill("让 founder 能从 Cockpit 创建粗粒度工作项。");
  await dialog.getByLabel(/成功判据/).fill("Brain 返回 opaque Task ID\n不会创建 Hermes Card");
  await page.getByRole("button", { name: "确认创建" }).click();

  await expect(page.getByText("工作项 opaque-created-task 已创建")).toBeVisible();
  expect(submitted).toMatchObject({
    title: "建立 WorkItem 创建面",
    objective: "让 founder 能从 Cockpit 创建粗粒度工作项。",
    success_criteria: ["Brain 返回 opaque Task ID", "不会创建 Hermes Card"],
    labels: { kind: "feature", source: "founder", horizon: "this-cycle" },
  });
  expect(submitted).not.toHaveProperty("execution");
});

test("项目表单经 create-only wrapper 复用既有 project intent", async ({ page }) => {
  let submitted: Record<string, unknown> | null = null;
  await page.route("**/api/projects", async (route) => {
    submitted = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ id: "it-project-create", slug: "context-lab", state: "applied" }),
    });
  });

  await page.goto("/?v=map&kind=projects");
  await page.getByRole("button", { name: "新建项目" }).click();
  await expect(page.getByRole("dialog", { name: "新建项目" })).toBeVisible();
  await expect(page.getByText("Project 声明 · project_upsert · 默认 private")).toBeVisible();
  await page.getByLabel("Slug").fill("context-lab");
  await page.getByLabel("名称").fill("Context Lab");
  await page.getByLabel("项目路由描述").fill("验证新的上下文编译方法并沉淀可复用证据。");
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

test("AI 创建助手逐轮展示服务端受控选择", async ({ page }) => {
  let calls = 0;
  await page.route("**/api/creation/step", async (route) => {
    calls += 1;
    const body = route.request().postDataJSON() as Record<string, unknown>;
    expect(body.kind).toBe("work-item");
    if (calls === 1) {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        type: "creation_question",
        kind: "work-item",
        draft: { title: "梳理创建链", objective: "让创建链可被人审查。" },
        question: {
          field: "project_ref",
          prompt: "它归属哪个项目？",
          input: "single",
          options: [{ value: "project://one-creator", label: "One-Creator" }],
        },
      }) });
      return;
    }
    expect(body).toMatchObject({ field: "project_ref", answer: "project://one-creator" });
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
      type: "creation_question",
      kind: "work-item",
      draft: { title: "梳理创建链", objective: "让创建链可被人审查。", project_ref: "project://one-creator" },
      question: {
        field: "labels.kind",
        prompt: "这项工作的性质是什么？",
        input: "single",
        options: [{ value: "feature", label: "功能" }, { value: "research", label: "研究" }],
      },
    }) });
  });

  await page.goto("/?v=runs");
  await page.getByRole("button", { name: "新建工作项" }).click();
  await page.getByRole("radio", { name: "AI 引导" }).click();
  await page.getByLabel("你想推进什么结果？").fill("建立一条可审查的 WorkItem 创建链");
  await page.getByRole("button", { name: "开始" }).click();
  await page.getByLabel("它归属哪个项目？").selectOption("project://one-creator");
  await page.getByRole("button", { name: "继续" }).click();
  await expect(page.getByLabel("这项工作的性质是什么？")).toHaveValue("");
  await expect(page.getByRole("option", { name: "功能" })).toBeAttached();
  expect(calls).toBe(2);
});
