import { expect, test, type Page } from "@playwright/test";
import type { ProjectTask, TaskInputBinding } from "../../contract/task";
import {
  m9LeaseFixture, mockLeaseApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi,
  mockM8OperationsApi, mockM9AgentApi, mockProbeApi, mockReportedAutomationApi,
} from "../../web/ui-contract/fixtures";

// These exercise the actual desktop UI; owner persistence/CAS is verified by Python integration tests.
const documentRef = "project://algorithm_practice/context/interviews/decision.md";
const generation = "00000000-0000-4000-8000-000000000002";
const nativeRef = (gen: string) => `ctxg:v1:${Buffer.from("oc-app").toString("base64url")}:${gen}:${Buffer.from("method-evidence").toString("base64url")}`;
const methodRef = nativeRef(generation);
const graphVersion = {
  graph_id: "oc-app", generation_uuid: generation, revision: "12", node_id: "method-evidence",
  definition_digest: `sha256:${"b".repeat(64)}`, profile_digest: `sha256:${"c".repeat(64)}`,
  manifest_digest: `sha256:${"d".repeat(64)}`, reference: methodRef, skill_node_ids: [],
};

function task(id = "901", title = "核对访谈结论"): ProjectTask {
  return {
    id, ref: `work://task/${id}`, context_ref: `work://task/${id}/context`,
    project: null, title, description: "", status: "ready", assignee: null,
    dependencies: [], dependency_edges: [], context_bindings: [],
    affair_ref: `work://task/${id}`,
    dag: { root_id: id, root_ids: [id], role: "root", size: 1 },
    execution: { mode: "manual", hand: null, materials_committed: false },
    revision: `rev-${id}-1`,
  };
}

async function sharedWork(page: Page, initial = task()) {
  const fixture = {
    task: initial, created: true, held: false, sourceChanged: false,
    otherRoots: [] as ProjectTask[],
    calls: [] as { path: string; body: Record<string, unknown> }[],
  };
  const all = () => fixture.created ? [fixture.task, ...fixture.otherRoots] : [];
  const bump = () => { fixture.task = { ...fixture.task, revision: `${fixture.task.revision}-next` }; };
  await mockLeaseApi(page, null);
  await page.route((url) => url.pathname === "/v1/work/task", (route) => {
    const id = new URL(route.request().url()).searchParams.get("task_id");
    const selected = all().find((row) => row.id === id);
    return selected ? route.fulfill({ json: selected }) : route.fulfill({ status: 404, json: { detail: "No such Task" } });
  });
  await page.route((url) => url.pathname === "/v1/work/board", (route) => {
    const status = new URL(route.request().url()).searchParams.get("status");
    const rows = all().filter((row) => (row.affair_summary?.state ?? row.status) === status);
    return route.fulfill({ json: {
      schema_version: "oc.task-board-column/2", level: "root", status,
      project: null, query: "", count: rows.length, total: rows.length, tasks: rows, next_cursor: null,
    } });
  });
  await page.route((url) => url.pathname === "/v1/work/tasks", (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      fixture.calls.push({ path: "/v1/work/tasks", body });
      fixture.task = { ...fixture.task, title: String(body.title) };
      fixture.created = true;
      return route.fulfill({ status: 201, json: { ok: true, task: fixture.task } });
    }
    return route.fulfill({ json: { project: null, tasks: all(), count: all().length, truncated: false } });
  });
  await page.route((url) => url.pathname === "/v1/work/context", (route) => route.fulfill({ json: {
    schema_version: "oc.task-context-view/2", task_ref: fixture.task.ref, root_task_id: fixture.task.id,
    scope: "task", trust: "working", context_ref: fixture.task.context_ref, documents: [],
  } }));
  await page.route((url) => url.pathname === "/v1/work/comments", (route) => route.fulfill({ json: {
    project: null, task_id: fixture.task.id, comments: [], count: 0,
  } }));
  await page.route((url) => url.pathname === "/v1/work/tasks/prepare", (route) => {
    const body = route.request().postDataJSON() as Record<string, unknown>;
    fixture.calls.push({ path: "/v1/work/tasks/prepare", body });
    fixture.task = { ...fixture.task, execution: { ...fixture.task.execution, materials_committed: true } };
    bump();
    return route.fulfill({ json: { ok: true, task: fixture.task } });
  });
  await page.route((url) => url.pathname === "/v1/work/input-candidates", (route) => route.fulfill({ json: {
    documents: { candidates: [{ ref: documentRef, name: "客户访谈", kind: "file", description: "第一手访谈摘要" }], truncated: false },
    methods: { candidates: [{ ref: methodRef, name: "证据复核方法", kind: "role", description: "先核对来源，再区分事实与判断",
      node_id: graphVersion.node_id }], truncated: false },
  } }));
  await page.route((url) => url.pathname === "/v1/work/context-bindings", (route) => {
    const body = route.request().postDataJSON() as { task_id: string; bindings: TaskInputBinding[]; expected_revision: string };
    fixture.calls.push({ path: "/v1/work/context-bindings", body });
    if (fixture.held) return route.fulfill({ status: 409, json: { error: "work_task_held", detail: "请先交还任务，再调整读取依据。" } });
    fixture.task = { ...fixture.task, context_bindings: body.bindings.map((row) => ({
      ...row, version: row.ref.startsWith("ctxg:") ? { graph_version: graphVersion } : { etag: "a".repeat(64) },
    })) };
    bump();
    return route.fulfill({ json: { ok: true, task: fixture.task } });
  });
  await page.route((url) => url.pathname === "/v1/work/inputs", (route) => route.fulfill({ json: {
    schema: "oc.work-inputs/1", task_ref: fixture.task.ref, complete: !fixture.sourceChanged,
    documents: [], methods: [],
    omissions: fixture.sourceChanged ? (fixture.task.context_bindings ?? []).filter((row) => row.required).map((row) => ({
      ref: row.ref, required: true, reason: row.ref.startsWith("ctxg:") ? "source_version_unavailable" : "source_changed",
    })) : [],
    budget: { limit_bytes: 262144, content_bytes: 0, remaining_bytes: 262144 },
  } }));
  await page.route((url) => url.pathname === "/v1/work/lease/control", (route) => {
    const body = route.request().postDataJSON() as Record<string, unknown>;
    fixture.calls.push({ path: "/v1/work/lease/control", body });
    fixture.task = { ...fixture.task, affair_control: body.action === "resume" ? null : String(body.action) };
    bump();
    return route.fulfill({ json: { ok: true, controls: [] } });
  });
  await page.route((url) => url.pathname === "/v1/work/dependencies/add", (route) => {
    const body = route.request().postDataJSON() as { depends_on: string; dependency_scope: "task" | "affair" };
    fixture.calls.push({ path: "/v1/work/dependencies/add", body });
    fixture.task = { ...fixture.task, dependencies: [...fixture.task.dependencies, body.depends_on],
      dependency_edges: [...(fixture.task.dependency_edges ?? []), { depends_on: body.depends_on, scope: body.dependency_scope }] };
    bump();
    return route.fulfill({ json: { ok: true, task: fixture.task } });
  });
  await page.route((url) => url.pathname === "/v1/work/dag", (route) => route.fulfill({ json: {
    schema_version: "oc.task-dag/2", project: null, root_id: fixture.task.id, selected_id: fixture.task.id,
    cards: [fixture.task], links: [], truncated: false,
    external_prerequisites: fixture.task.dependencies.map((id) => ({
      ref: `work://task/${id}`, id, available: true, title: id === "700" ? "共享前置" : "额外前置", status: "done",
    })),
  } }));
  return fixture;
}

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page); await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page); await mockM9AgentApi(page);
});

test("a title-only standalone Work can be prepared and use selected material plus a handless method", async ({ page }) => {
  const fixture = await sharedWork(page);
  fixture.created = false;
  await page.goto("/cockpit?v=work");
  await page.locator('[data-action="work/new-task"]').click();
  const create = page.getByRole("dialog", { name: "新建任务", exact: true });
  await create.getByLabel("标题", { exact: true }).fill("核对访谈结论");
  await expect(create.getByLabel(/完成标准/)).not.toHaveAttribute("required", "");
  await create.getByRole("button", { name: "记下这件事", exact: true }).click();
  await expect(page).toHaveURL(/task=901/);
  expect(fixture.calls[0].body).toMatchObject({ title: "核对访谈结论", execution_mode: "manual" });
  expect(fixture.calls[0].body).not.toHaveProperty("acceptance");
  expect(fixture.calls[0].body).not.toHaveProperty("project");
  await page.locator('[data-action="work/prepare"]').click();
  const prepare = page.getByRole("dialog", { name: "准备开工", exact: true });
  await prepare.getByLabel("完成标准（每行一条）").fill("每项结论都附来源");
  await prepare.getByLabel("执行约定与注意事项").fill("先核对材料，不自动公开");
  await prepare.getByRole("button", { name: "保存执行约定", exact: true }).click();
  await expect(prepare).toHaveCount(0);
  expect(fixture.calls.find((row) => row.path.endsWith("/prepare"))?.body).toMatchObject({
    task_id: "901", acceptance: ["每项结论都附来源"], expected_revision: "rev-901-1",
  });
  await page.locator('[data-action="work/inputs"]').click();
  const picker = page.getByRole("dialog", { name: "选择本次依据", exact: true });
  await picker.getByRole("checkbox", { name: /客户访谈/ }).check();
  await picker.getByRole("checkbox", { name: /证据复核方法/ }).check();
  await picker.screenshot({ path: test.info().outputPath("selected-inputs.png") });
  await picker.getByRole("button", { name: "保存依据", exact: true }).click();
  await expect(picker).toHaveCount(0);
  const request = fixture.calls.find((row) => row.path.endsWith("/context-bindings"));
  expect(request?.body).toMatchObject({ task_id: "901", expected_revision: "rev-901-1-next" });
  expect(fixture.task.context_bindings?.map((row) => row.ref)).toEqual([documentRef, methodRef]);
  fixture.sourceChanged = true;
  await page.reload();
  await expect(page.getByText(/来源已变化，需要重新选择版本/)).toBeVisible();
  await expect(page.getByText(/选定的历史版本不可用/)).toBeVisible();
  expect(fixture.task.id).toBe("901");
});

test("method rebasing sends the new native ref and a held Task surfaces the refusal", async ({ page }) => {
  const oldGeneration = "00000000-0000-4000-8000-000000000001";
  const original = task("305", "执行中的证据复核");
  original.status = "running";
  original.context_bindings = [{ ref: nativeRef(oldGeneration), required: true, usage: "证据复核方法",
    version: { graph_version: { ...graphVersion, generation_uuid: oldGeneration, reference: nativeRef(oldGeneration), revision: "11" } } }];
  const fixture = await sharedWork(page, original);
  fixture.held = true; fixture.sourceChanged = true;
  await mockLeaseApi(page, { ...m9LeaseFixture, state: "active" });
  await page.goto("/cockpit?v=work&task=305");
  await page.locator('[data-action="work/inputs"]').click();
  const picker = page.getByRole("dialog", { name: "选择本次依据", exact: true });
  await expect(picker.getByRole("checkbox", { name: /证据复核方法/ })).toBeVisible();
  await picker.getByRole("button", { name: "改用当前版本", exact: true }).click();
  await picker.getByRole("button", { name: "保存依据", exact: true }).click();
  await expect(picker.getByRole("alert")).toContainText("请先交还任务");
  expect(fixture.calls.at(-1)?.body).toMatchObject({ bindings: [{ ref: methodRef, version: null }] });
  expect(fixture.task.context_bindings?.[0].ref).toBe(nativeRef(oldGeneration));
});

test("independent affairs keep their own cards and whole-affair pause and resume are explicit", async ({ page }) => {
  const first = task("701", "调查客户反馈"), second = task("702", "调整帮助文档");
  for (const row of [first, second]) {
    row.dependencies = ["700"];
    row.dependency_edges = [{ depends_on: "700", scope: "affair" }];
  }
  const fixture = await sharedWork(page, first);
  fixture.otherRoots = [second];
  await page.goto("/cockpit?v=work");
  await expect(page.locator('.oc-m5-board [data-task-row="701"]')).toBeVisible();
  await expect(page.locator('.oc-m5-board [data-task-row="702"]')).toBeVisible();
  await page.locator('.oc-m5-board [data-task-row="701"]').click();
  await expect(page.getByLabel("前置作用范围")).toHaveValue("affair");
  await page.getByLabel("前置作用范围").selectOption("task");
  await page.getByLabel("上游 Task 编号").fill("703");
  await page.getByLabel("上游 Task 编号").press("Enter");
  await expect.poll(() => fixture.calls.some((row) => row.path.endsWith("/dependencies/add"))).toBe(true);
  expect(fixture.calls[0].body).toMatchObject({ task_id: "701", depends_on: "703", dependency_scope: "task", expected_revision: "rev-701-1" });
  await page.locator('[data-action="work/pause"]').click();
  await expect(page.locator('[data-action="work/resume"]')).toBeVisible();
  await expect(page.locator('[data-action="work/pause"]')).toHaveCount(0);
  await page.locator('[data-action="work/resume"]').click();
  await expect(page.locator('[data-action="work/pause"]')).toBeVisible();
  const controls = fixture.calls.filter((row) => row.path.endsWith("/lease/control"));
  expect(controls.map((row) => row.body)).toEqual([
    expect.objectContaining({ task_id: "701", action: "pause", scope: "affair" }),
    expect.objectContaining({ task_id: "701", action: "resume", scope: "affair" }),
  ]);
  expect(second.dag.root_id).toBe("702");
  await page.getByRole("navigation", { name: "任务的两种看法" }).getByRole("link", { name: "依赖图" }).click();
  await expect(page.getByText("独立前置（不属于这件事）", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "共享前置", exact: true })).toBeVisible();
  await expect(page).toHaveURL(/task=701/);
});

test("Space metadata is reviewed and a partial committed import never displays success", async ({ page }) => {
  await page.route((url) => url.pathname === "/v1/space/tree", (route) => route.fulfill({ json: {
    path: "", local_path: null, entries: [],
  } }));
  await page.route((url) => url.pathname === "/v1/space/import/preview", (route) => route.fulfill({ json: {
    import_id: "space-review", projects: { create: [], update: 1, unchanged: 0, directories: 1, metadata: 1, refused: [],
      metadata_preview: [{ path: "projects/demo/interviews/decision.md",
        before: { doc_type: "notes", tags: ["local"], curated: true },
        after: { doc_type: "interview", tags: ["source"], curated: false } }], metadata_preview_truncated: false },
    team: { changes: 0, refused: [] }, work: { skipped: 0 }, agents: { skipped: 0 },
    limits: ["外来来源不授予本地认可。"],
  } }));
  await page.route((url) => url.pathname === "/v1/space/import/commit", (route) => route.fulfill({ json: {
    projects: { created: 0, files_written: 1 }, team: { revision: null }, complete: false,
    failed: [{ path: "projects/demo/interviews/decision.md", reason: "正文已写入，元数据需要恢复", committed: true }],
  } }));
  await page.goto("/cockpit?v=system&system=files");
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "导入", exact: true }).click();
  await (await chooser).setFiles({ name: "space.zip", mimeType: "application/zip", buffer: Buffer.from("bounded archive fixture") });
  const preview = page.getByRole("dialog", { name: "导入预览", exact: true });
  await preview.getByText(/核对资料分类与来源/).click();
  await expect(preview.getByText(/包含本地认可记录/)).toBeVisible();
  await preview.getByRole("button", { name: "确认导入", exact: true }).click();
  const partial = page.getByRole("dialog", { name: "导入未全部完成", exact: true });
  await expect(partial.getByRole("alert")).toContainText("元数据需要恢复");
  await expect(partial.getByText(/已有写入，先核对恢复状态/)).toBeVisible();
  await expect(page.getByRole("dialog", { name: "导入完成", exact: true })).toHaveCount(0);
  await expect(partial.getByRole("button", { name: "关闭", exact: true })).toBeVisible();
});

test("Project has one directory tree and ordinary material folders do not require a document genre", async ({ page }) => {
  const prefix = "project://algorithm_practice/context";
  await page.route((url) => url.pathname === "/v1/project-resources/list", (route) => {
    const path = new URL(route.request().url()).searchParams.get("path") ?? "";
    return route.fulfill({ json: { ref: `${prefix}${path ? `/${path}` : ""}`, kind: "listing", writable: true,
      count: 1, truncated: false, entries: path === "interviews" ? [{
        ref: `${prefix}/interviews/decision.md`, name: "decision.md", kind: "file", bytes: 42, etag: "a".repeat(64), editable: true,
      }] : [{ ref: `${prefix}/interviews`, name: "interviews", kind: "directory", etag: "b".repeat(64), editable: true }] } });
  });
  await page.route((url) => url.pathname === "/v1/project-resources/read", (route) => route.fulfill({ json: {
    ref: `${prefix}/interviews/decision.md`, kind: "file", content: "# 客户访谈\n\n先组织材料，不强制六种文种。",
    encoding: "utf-8", bytes: 64, etag: "a".repeat(64), truncated: false,
  } }));
  await page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice");
  await expect(page.getByRole("tree", { name: "项目目录", exact: true })).toHaveCount(1);
  await page.locator('[data-resource-path="interviews"]').click();
  await page.locator('[data-resource-path="interviews/decision.md"]').click();
  await expect(page.getByText("先组织材料，不强制六种文种。", { exact: true })).toBeVisible();
  await expect(page.locator('[data-action="project/edit"]')).toBeEnabled();
  await expect(page.getByRole("link", { name: "相关工作", exact: true })).toHaveAttribute("href", /v=work&project=algorithm_practice/);
  await expect(page).toHaveURL(/path=interviews/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("Team discovers a responsibility without an execution Profile and method selection survives reload", async ({ page }) => {
  const content = "先核对一手来源，再把事实与推断分开。";
  const bytes = Buffer.byteLength(content, "utf8");
  const card = { ref: methodRef, node_id: graphVersion.node_id, name: "证据复核方法", kind: "role",
    description: "不绑定执行器的通用做法", role: "evidence", role_ref: methodRef, origin: "captured", graph_version: graphVersion };
  const role = { name: "evidence", title: card.name, description: card.description, project: "*",
    tags: [], skills: [], compatible_harnesses: [], origin: "captured", assignable: false, hand: "",
    division: "", mcp: [], plugins: [], is_orchestrator: false, graph_version: graphVersion };
  await page.route((url) => url.pathname === "/v1/team/methods", (route) => route.fulfill({ json: {
    schema: "oc.team-methods/1", methods: [card], count: 1, truncated: false,
  } }));
  await page.route((url) => url.pathname === "/v1/team/method", (route) => route.fulfill({ json: {
    ...card, content, bytes, total_bytes: bytes, truncated: false, text_only: true,
  } }));
  await page.route((url) => url.pathname === "/v1/team/role", (route) => route.fulfill({ json: role }));
  await page.route((url) => url.pathname === "/v1/team/roster", (route) => route.fulfill({ json: {
    count: 1, roles: [role], business_roles: [role], profiles: [], candidates: [],
    groups: { "内置": 0, "我沉淀的": 1, "培养中": 0 },
  } }));
  await page.goto("/cockpit?v=team");
  await page.getByRole("searchbox", { name: "查找职责与做法", exact: true }).fill("证据");
  await page.getByRole("button", { name: "查看方法「证据复核方法」（evidence）", exact: true }).click();
  await expect(page).toHaveURL(/method_ref=ctxg/);
  await expect(page.getByText("先核对一手来源，再把事实与推断分开。", { exact: true })).toBeVisible();
  const selected = page.url();
  await page.reload();
  await expect(page).toHaveURL(selected);
  await expect(page.getByText("先核对一手来源，再把事实与推断分开。", { exact: true })).toBeVisible();
});
