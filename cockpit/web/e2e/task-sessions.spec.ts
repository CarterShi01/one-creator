import { expect, test } from "@playwright/test";

const task = {
  id: "41", ref: "kanban://one-creator/_work/41", project: "one-creator",
  board: "one-creator/_work", title: "人工实现", description: "完成真实链路",
  status: "ready", assignee: null, dependencies: [], dag: { root_id: "41", root_ids: ["41"], role: "root", size: 1 },
  execution: { mode: "manual", hand: null }, revision: "r1",
};

function taskPage() {
  return { observed_at: "2026-08-31T00:00:00Z", project: "one-creator", board: "one-creator/_work",
    tasks: [task], graph: { root_id: "", cards: [task], links: [], truncated: false } };
}

test.beforeEach(async ({ page }) => {
  await page.route("**/api/projects/one-creator/tasks", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(taskPage()),
  }));
});

test("人工 Task 默认创建空 Session 并直接打开现场", async ({ page }) => {
  const creates: Record<string, unknown>[] = [];
  await page.route("**/api/projects/one-creator/tasks/41/execution", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      schema_version: "oc.task-execution/2", observed_at: "2026-08-31T00:00:00Z", partial: false,
      task, bindings: [], attempts: [], resources: { availability: "available",
        agents: [{ ref: "pi", name: "Pi HY3", harness: "pi" }], hosts: [] },
    }),
  }));
  await page.route("**/api/projects/one-creator/tasks/41/sessions", async (route) => {
    creates.push(route.request().postDataJSON() as Record<string, unknown>);
    return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({
      session: { ref: "session-manual" },
      binding: { provider_session_ref: "session-manual" },
    }) });
  });
  await page.goto("/?v=map&kind=projects&obj=project%3Aone-creator&ptab=work");
  await page.getByRole("button", { name: /人工实现/ }).click();
  await expect(page.getByText("新建工作 Session")).toBeVisible();
  await page.getByRole("button", { name: "创建并打开" }).click();
  await expect(page).toHaveURL(/session=session-manual/);
  expect(creates).toHaveLength(1);
  expect(creates[0].dispatch_initial).toBe(false);
  expect(String(creates[0].request_id)).toMatch(/^[0-9a-f-]{36}$/);
  await expect(page.getByText(/Project one-creator · Task #41 · 人工/)).toBeVisible();
});

test("人工 Task 关联已有 Session 后可解除且不调用 Session 删除", async ({ page }) => {
  let attached = false;
  const releaseCalls: string[] = [];
  const deleteCalls: string[] = [];
  await page.route("**/api/projects/one-creator/tasks/41/execution", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      schema_version: "oc.task-execution/2", observed_at: "2026-08-31T00:00:00Z", partial: false,
      task, attempts: [], resources: { availability: "available", agents: [], hosts: [] },
      bindings: attached ? [{ binding: {
        schema_version: "oc.task-session-binding/3",
        binding_id: "tsb_00000000000000000000000000000001", project: "one-creator", task_id: "41",
        provider_session_ref: "session-existing", provider_agent_ref: "pi", origin: "manual_attached",
        runner_ref: null, runner_revision: null, revision: 1, created_at: "2026-08-31T00:00:00Z", released_at: null,
      }, session: { ref: "session-existing", title: "已有现场", status: "idle", agent_ref: "pi",
        host_ref: "host-bj", runner_online: false, host_online: true, pending_elicitations: 0 },
        usage: { input_tokens: 1, output_tokens: 1, total_tokens: 2, total_cost_usd: 0 } }] : [],
    }),
  }));
  await page.route("**/api/projects/one-creator/tasks/41/session-candidates", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({ sessions: [{
      ref: "session-existing", title: "已有现场", agent_ref: "pi", agent_name: "Pi", host_ref: "host-bj",
      status: "idle", updated_at: 1, selectable: true, active_binding: null,
    }] }),
  }));
  await page.route("**/api/projects/one-creator/tasks/41/sessions/attach", (route) => {
    attached = true;
    return route.fulfill({ status: 201, contentType: "application/json", body: "{}" });
  });
  await page.route("**/api/task-session-bindings/**", (route) => {
    if (route.request().method() === "DELETE") {
      releaseCalls.push(route.request().url()); attached = false;
      return route.fulfill({ status: 200, contentType: "application/json", body: "{}" });
    }
    deleteCalls.push(route.request().url());
    return route.abort();
  });
  await page.goto("/?v=map&kind=projects&obj=project%3Aone-creator&ptab=work");
  await page.getByRole("button", { name: /人工实现/ }).click();
  await page.getByRole("button", { name: "读取可关联 Session" }).click();
  await page.getByRole("combobox", { name: "" }).last().selectOption("session-existing");
  await page.getByRole("button", { name: "关联 Session" }).click();
  await expect(page.getByText("已有现场", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "解除关联" }).click();
  await expect(page.getByText("这个 Task 尚未关联 Session。")).toBeVisible();
  expect(releaseCalls).toHaveLength(1);
  expect(deleteCalls).toHaveLength(0);
});
