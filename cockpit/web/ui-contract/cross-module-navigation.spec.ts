import { expect, test, type Route } from "@playwright/test";

const task = {
  id: "305", ref: "kanban://one-creator/wi_fixture_projection-cockpit/305",
  project: "one-creator", board: "one-creator/_work", title: "公网端点准入机制选型",
  description: "确认公网端点硬门条件", status: "blocked", assignee: "automation-operator",
  dependencies: [], dag: { root_id: "305", root_ids: ["305"], role: "root", size: 1 }, execution: { mode: "automatic", hand: "pi" }, revision: "r305",
};

test("今日消息可精确进入 Task，并由浏览器返回恢复同一消息", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.route("**/api/overview", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      assembled_at: "2026-08-31T00:00:00Z",
      focus: { mainline: "完成跨模块导航", weekly: [], notdoing: [] },
      sources: { focus: { ok: true, state: "ok" }, tasks: { ok: true, state: "ok" } },
      messages: [{
        id: "gate-4818", severity: "critical", group: "decision",
        summary: "公网端点准入机制选型触发硬门",
        evidence_ref: { label: task.ref, href: task.ref },
        action_ref: { label: "打开 Project", href: "project://one-creator" },
        origin: { kind: "project", slug: "one-creator", label: "one-creator" },
      }],
    }),
  }));
  await page.route("**/api/projects/one-creator/tasks", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      observed_at: "2026-08-31T00:00:00Z", project: "one-creator", board: "one-creator/_work",
      tasks: [task], graph: { root_id: "305", cards: [{ ...task, depth: 0 }], links: [], truncated: false },
    }),
  }));
  await page.route("**/api/projects/one-creator/tasks/305/execution", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      schema_version: "oc.task-execution/2", observed_at: "2026-08-31T00:00:00Z",
      partial: false, task, bindings: [], attempts: [],
      resources: { availability: "available", agents: [], hosts: [] },
    }),
  }));

  await page.goto("/?msg=gate-4818");
  const message = page.locator("#message-gate-4818");
  await expect(message).toHaveAttribute("data-selected", "true");
  await message.getByRole("link", { name: "kanban://one-creator/wi_fixture_projection-cockpit/305" }).click();

  await expect(page).toHaveURL(/obj=project%3Aone-creator/);
  await expect(page).toHaveURL(/ptab=work/);
  await expect(page).toHaveURL(/task=305/);
  await expect(page.getByRole("region", { name: "Task 305" })).toBeVisible();

  await page.goBack();
  await expect(page).toHaveURL(/msg=gate-4818/);
  await expect(message).toHaveAttribute("data-selected", "true");
});

test("Task 的 Hand 进入运行中心精确 Hand 行", async ({ page }) => {
  await page.route("**/api/projects/one-creator/tasks", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      observed_at: "2026-08-31T00:00:00Z", project: "one-creator", board: "one-creator/_work",
      tasks: [task], graph: { root_id: "305", cards: [{ ...task, depth: 0 }], links: [], truncated: false },
    }),
  }));
  await page.route("**/api/projects/one-creator/tasks/305/execution", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      schema_version: "oc.task-execution/2", observed_at: "2026-08-31T00:00:00Z",
      partial: false, task, bindings: [], attempts: [],
      resources: { availability: "available", agents: [], hosts: [] },
    }),
  }));
  await page.route("**/api/runtime-center", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      schema_version: "oc.runtime-center/3", observed_at: "2026-08-31T00:00:00Z", partial: false,
      summary: { automation_worker: "available", prefect: "available", automation_projects: 0,
        confirmed_workspaces: 0, available_runners: 0, total_runners: 0, online_hosts: 0,
        running_sessions: 0, waiting_human: 0, failed: 0 },
      worker: { availability: "available", observed_at: "2026-08-31T00:00:00Z",
        deployments: [], last_scan: null }, sources: {}, projects: [], runners: [],
      team: { profiles: [{ name: "automation-operator", hand: "pi", project: "*", description: "自动执行" }],
        hands: [{ name: "pi", display: "Pi", harnesses: ["pi"] }] },
      resources: { agents: [], hosts: [], harnesses: [] }, sessions: [],
    }),
  }));
  await page.goto("/?v=map&kind=projects&obj=project%3Aone-creator&ptab=work&task=305");
  await page.getByRole("link", { name: "Hand pi →" }).click();
  await expect(page).toHaveURL(/v=workbench/);
  await expect(page).toHaveURL(/runtime_resource=hand%3Api/);
  await expect(page.locator('[id="runtime-resource-hand%3Api"]')).toBeFocused();
});

test("笔记深链跟随 Back/Forward，较慢的旧正文不会覆盖新选择", async ({ page }) => {
  await page.route("**/api/knowledge", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      observed_at: "2026-08-31T00:00:00Z",
      notebook: [{ name: "inbox/a.md" }, { name: "inbox/b.md" }],
      memory: { global: [], projects: [], current: null },
      sources: { notebook: { ok: true, state: "ok" }, memory: { ok: true, state: "empty" } },
    }),
  }));
  await page.route("**/api/notebook/read?*", async (route) => {
    const path = new URL(route.request().url()).searchParams.get("path");
    if (path === "inbox/a.md") await new Promise((resolve) => setTimeout(resolve, 180));
    await route.fulfill({
      status: 200, contentType: "application/json",
      body: JSON.stringify({ file: path, content: path === "inbox/a.md" ? "A 的正文" : "B 的正文" }),
    });
  });

  await page.goto("/?v=memory&knowledge=notebook");
  await page.getByRole("button", { name: /inbox.*2/ }).click();
  await page.getByRole("button", { name: "a.md", exact: true }).click();
  await page.getByRole("button", { name: "b.md", exact: true }).click();
  await expect(page).toHaveURL(/note=inbox%2Fb.md/);
  await expect(page.getByText("B 的正文", { exact: true })).toBeVisible();
  await page.waitForTimeout(250);
  await expect(page.getByText("A 的正文", { exact: true })).toHaveCount(0);

  await page.goBack();
  await expect(page).toHaveURL(/note=inbox%2Fa.md/);
  await expect(page.getByText("A 的正文", { exact: true })).toBeVisible();
  await page.goBack();
  await expect(page).not.toHaveURL(/note=/);
  await expect(page.getByText("选左边一篇看原文。编辑仍在 Obsidian。", { exact: true })).toBeVisible();
});

test("390px 下 Team Resource 可沿显式关系进入 Infra backend 与 Machine", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  const withMachine = async (route: Route) => {
    const response = await route.fetch();
    const value = await response.json() as {
      infra: Array<{ items: Array<{ name: string; machine_ref?: string }> }>;
    };
    const backend = value.infra.flatMap((group) => group.items)
      .find((item) => item.name === "bridge-socat-browser");
    if (backend) backend.machine_ref = "machine://core-host";
    await route.fulfill({ response, json: value });
  };
  // The object view has its own scoped resource endpoint; patch both page
  // projections so the test exercises an authority-supplied machine_ref at
  // every navigation step instead of relying on React Query's cache.
  await page.route("**/api/space", withMachine);
  await page.route("**/api/space/*/*", withMachine);

  await page.goto("/?v=map&kind=team&obj=team-resource%3Aa-browser");
  await expect(page.getByRole("heading", { level: 1, name: "a-browser" })).toBeVisible();
  await page.getByRole("link", { name: /bridge-socat-browser/ }).click();
  await expect(page).toHaveURL(/obj=infra%3Abridge-socat-browser/);
  await page.getByRole("link", { name: /Core Ubuntu Host/ }).click();
  await expect(page).toHaveURL(/obj=infra%3Acore-host/);
  await expect(page.getByRole("heading", { level: 1, name: "Core Ubuntu Host" })).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);

  await page.goBack();
  await expect(page.getByRole("heading", { level: 1, name: "bridge-socat-browser" })).toBeVisible();
});

test("失效 Task 深链保留项目上下文，不回退到第一条 Task", async ({ page }) => {
  await page.route("**/api/projects/one-creator/tasks", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      observed_at: "2026-08-31T00:00:00Z", project: "one-creator", board: "one-creator/_work",
      tasks: [task], graph: { root_id: "305", cards: [{ ...task, depth: 0 }], links: [], truncated: false },
    }),
  }));
  await page.goto("/?v=map&kind=projects&obj=project%3Aone-creator&ptab=work&task=999");
  await expect(page.getByText("Task #999 不存在或当前身份不可见；项目任务仍可继续浏览。", { exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "Task 305" })).toHaveCount(0);
  await page.getByRole("button", { name: "清除失效定位" }).click();
  await expect(page).not.toHaveURL(/task=/);
});

test("Cron Job 用 URL 打开，浏览器 Back 关闭详情且精确关系按 ref 呈现", async ({ page }) => {
  const job = {
    id: "daily", name: "每日复盘", schedule: "0 9 * * *", schedule_display: "每天 09:00",
    enabled: true, state: "idle", next_run_at: null, last_run_at: null, last_status: null,
    last_error: null, profile: "architect", model: null, provider: null, skills: [], deliver: null,
    repeat: true, no_agent: false, has_prompt: true, has_script: false,
    project_ref: "project://one-creator", profile_ref: "team://role/architect",
    last_session_ref: "omnigent-session://session-daily",
  };
  await page.route("**/api/automation", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      observed_at: "2026-08-31T00:00:00Z", jobs: [job], source: { ok: true, state: "ok" },
    }),
  }));
  await page.route("**/api/cron/job/daily", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      ...job, prompt: "复盘今天", script: null,
    }),
  }));
  await page.route("**/api/cron/job/daily/runs?*", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      job_id: "daily", runs: [], total: 0, offset: 0,
    }),
  }));

  await page.goto("/?v=assistant&assistant=automation");
  await expect(page.getByRole("link", { name: "项目", exact: true })).toHaveAttribute("href", /obj=project%3Aone-creator/);
  await expect(page.getByRole("link", { name: "@architect", exact: true })).toHaveAttribute("href", /obj=role%3Aarchitect/);
  await page.getByRole("button", { name: "每日复盘", exact: true }).click();
  await expect(page).toHaveURL(/job=daily/);
  const drawer = page.getByRole("dialog", { name: /每日复盘/ });
  await expect(drawer).toBeVisible();
  await expect(drawer.getByRole("link", { name: "上次 Session", exact: true })).toHaveAttribute("href", /session=omnigent-session/);

  await page.goBack();
  await expect(page).not.toHaveURL(/job=/);
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("desk:// 深链恢复精确目录与文件，Back 返回父目录", async ({ page }) => {
  await page.route("**/api/desk/stat?*", (route) => {
    const path = new URL(route.request().url()).searchParams.get("path") ?? "";
    const directory = path === "inbox";
    return route.fulfill({
      status: 200, contentType: "application/json", body: JSON.stringify({
        ok: true, entry: { ref: `desk://${path}`, name: path.split("/").at(-1),
          kind: directory ? "directory" : "file", etag: "e1", size: directory ? 0 : 8 },
      }),
    });
  });
  await page.route("**/api/desk/list?*", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      ok: true, entries: [{ ref: "desk://inbox/note.txt", name: "note.txt", kind: "file", size: 8 }],
    }),
  }));
  await page.route("**/api/desk/read?*", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      ok: true, file: { ref: "desk://inbox/note.txt", name: "note.txt", kind: "file",
        encoding: "utf-8", content: "Desk 正文", etag: "e1", size: 8 },
    }),
  }));

  await page.goto("/?v=onboarding&system=files&desk_path=inbox");
  await expect(page.getByRole("button", { name: "inbox", exact: true })).toBeVisible();
  await page.getByRole("button", { name: /note.txt/ }).click();
  await expect(page).toHaveURL(/desk_path=inbox%2Fnote.txt/);
  await expect(page.getByText("Desk 正文", { exact: true })).toBeVisible();

  await page.goBack();
  await expect(page).toHaveURL(/desk_path=inbox(?:&|$)/);
  await expect(page.getByText("选择文件按需读取；目录不会递归扫描正文。", { exact: true })).toBeVisible();
});
