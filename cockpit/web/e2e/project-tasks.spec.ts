import { expect, test } from "@playwright/test";

test("Project Task 看板完成创建、状态和 DAG 依赖全流程", async ({ page }) => {
  const requests: Record<string, unknown>[] = [];
  const tasks = [
    {
      id: "11", ref: "kanban://one-creator/task/11", project: "one-creator",
      board: "one-creator/_work", title: "准备输入", description: "固定依赖",
      status: "done", assignee: null, dependencies: [], root_task_id: null,
      execution: { mode: "manual", lane_ref: null, hand_ref: null, host_selector: null }, revision: "r11",
    },
    {
      id: "12", ref: "kanban://one-creator/task/12", project: "one-creator",
      board: "one-creator/_work", title: "运行自动任务", description: "等待 Prefect",
      status: "ready", assignee: null, dependencies: ["11"], root_task_id: "11",
      execution: { mode: "automatic", lane_ref: "beijing-pi", hand_ref: null, host_selector: null }, revision: "r12",
    },
  ];
  const body = () => ({
    observed_at: "2026-08-30T00:00:00Z", project: "one-creator",
    board: "one-creator/_work", tasks,
    graph: { root_id: "11", cards: tasks.map((task, depth) => ({ ...task, depth })),
      links: [{ parent: "11", child: "12" }], truncated: false },
  });
  await page.route("**/api/projects/one-creator/tasks", async (route) => {
    if (route.request().method() === "POST") {
      const request = route.request().postDataJSON() as Record<string, unknown>;
      requests.push(request);
      if (request.action === "create") {
        tasks.push({
          id: "13", ref: "kanban://one-creator/task/13", project: "one-creator",
          board: "one-creator/_work", title: String(request.title),
          description: String(request.description ?? ""), status: "ready", assignee: null,
          dependencies: request.dependencies as string[], root_task_id: "11",
          execution: { mode: "automatic", lane_ref: String(request.lane_ref), hand_ref: null, host_selector: null },
          revision: "r13",
        });
      }
      return route.fulfill({ status: 201, contentType: "application/json", body: "{}" });
    }
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body()) });
  });
  await page.route("**/api/runtime-center", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      lanes: [{ lane_ref: "beijing-pi", name: "北京 Pi", status: "enabled" }],
      projects: [{ project: "one-creator", enabled: true, allowed_lane_refs: ["beijing-pi"] }],
    }),
  }));

  await page.goto("/?v=map&kind=projects&obj=project%3Aone-creator&ptab=work");
  await expect(page.getByText("one-creator/_work")).toBeVisible();
  await expect(page.getByRole("button", { name: /运行自动任务/ })).toBeVisible();

  await page.getByRole("button", { name: "DAG" }).click();
  await expect(page.getByRole("button", { name: "查看 Card 详情:准备输入" })).toBeVisible();
  await expect(page.getByRole("button", { name: "查看 Card 详情:运行自动任务" })).toBeVisible();

  await page.getByRole("button", { name: "新建 Task" }).click();
  await page.getByLabel("标题").fill("付费回归任务");
  await page.getByLabel("说明").fill("只返回 OC_PAID_E2E_OK");
  await page.getByLabel("依赖 Task ID").first().fill("11");
  await page.getByLabel("执行模式").selectOption("automatic");
  await page.getByLabel("Automation Lane").selectOption("beijing-pi");
  await page.getByRole("button", { name: "创建", exact: true }).click();

  await expect(page.getByText("3 个 Task")).toBeVisible();
  expect(requests).toEqual([{
    action: "create", title: "付费回归任务", description: "只返回 OC_PAID_E2E_OK",
    dependencies: ["11"], execution_mode: "automatic",
    lane_ref: "beijing-pi",
  }]);
});
