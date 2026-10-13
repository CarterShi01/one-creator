import { expect, test, type BrowserContext, type Page, type Response } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona } from "../../support/persona";
import { enterTaskDag } from "../../support/task-dag";

const project = persona.project;
const providerPort = process.env.OC_SYSTEM_E2E_PROVIDER_PORT ?? "5391";
const MUTATION_RESPONSE_TIMEOUT = 60_000;

async function openBoard(page: Page): Promise<void> {
  await enter(page, `/?v=map&kind=tasks&task_view=board&project=${encodeURIComponent(project)}`, "任务看板");
}

async function authorityTask(page: Page, title: string, knownId?: string): Promise<{ id: string; active: boolean; column: string }> {
  if (mode === "contract") {
    const response = await fetch(`http://127.0.0.1:${providerPort}/__e2e/state`);
    expect(response.ok).toBe(true);
    const state = await response.json() as {
      tasks: Array<{ id: string; title: string; active: boolean; column: string }>;
    };
    const task = state.tasks.find((item) => item.title === title);
    expect(task, `Provider authority must contain ${title}`).toBeTruthy();
    return { id: task!.id, active: task!.active, column: task!.column };
  }

  type AuthorityBody = {
    id?: string; title?: string; status?: string;
    tasks?: Array<{ id: string; title: string; status: string }>;
  };
  let task: AuthorityBody | undefined;
  await expect.poll(async () => {
    try {
      const response = knownId
        ? await page.request.get(`/api/projects/${encodeURIComponent(project)}/tasks/${knownId}`, { timeout: 30_000 })
        : await page.request.get(`/api/projects/${encodeURIComponent(project)}/tasks`, { timeout: 30_000 });
      if (!response.ok()) return false;
      const body = await response.json() as AuthorityBody;
      task = knownId ? body : body.tasks?.find((item) => item.title === title);
      return Boolean(task);
    } catch {
      return false;
    }
  }, {
    timeout: 120_000,
    intervals: [1_000, 2_000, 5_000, 10_000],
    message: `只读重试 OC authority，直到找到 ${title}`,
  }).toBe(true);
  const status = String(task!.status ?? "");
  const columns: Record<string, string> = {
    todo: "Backlog", ready: "Backlog", running: "Work in progress",
    blocked: "Blocked", done: "Done", archived: "Archived",
  };
  return { id: String(task!.id), active: status !== "archived", column: columns[status] ?? status };
}

async function closeContext(context: BrowserContext | undefined): Promise<void> {
  if (context) await context.close();
}

async function settleMutation(
  responsePromise: Promise<Response>,
  expectedStatus: number,
  reconcile: () => Promise<boolean>,
): Promise<void> {
  const response = await responsePromise.catch(() => undefined);
  if (response?.status() === expectedStatus) return;
  await expect.poll(async () => reconcile().catch(() => false), {
    timeout: 120_000,
    intervals: [2_000, 5_000, 10_000],
    message: `写响应${response ? `为 ${response.status()}` : "丢失"}时，只读取 authority 确认唯一结果，绝不重放写操作`,
  }).toBe(true);
}

async function authorityHasDependency(page: Page, taskId: string, dependencyId: string): Promise<boolean> {
  const response = await page.request.get(`/api/projects/${encodeURIComponent(project)}/tasks/${taskId}`, { timeout: 30_000 });
  if (!response.ok()) return false;
  const task = await response.json() as { dependencies?: string[] };
  return (task.dependencies ?? []).includes(dependencyId);
}

test("J03 人工任务从创建、推进、跨会话恢复到归档形成真实闭环", journey({
  id: "J03", area: "work", risk: "critical", cases: ["C020", "C021", "C022", "C023", "C024", "C025"], smoke: true, modes: ["contract", "full"], evidence: "deployed",
}), async ({ page, browser }, testInfo) => {
  test.setTimeout(mode === "full" ? 600_000 : 240_000);
  const title = mode === "full"
    ? `真人路径：Cockpit Next 系统 E2E ${Date.now()}`
    : "真人路径：交付 Cockpit Next 系统 E2E";
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  let recoveryContext: BrowserContext | undefined;
  let taskId = "";
  let upstreamId = "";
  let dagHref = "";
  observeTransport(page, transport);

  try {
    await test.step("登录并看到隔离项目的真实任务看板", async () => {
      await openBoard(page);
      await expect(page.getByRole("combobox", { name: "项目范围" })).toHaveValue(project);
      await checkpoint(page, testInfo, timeline, { case_id: "C020", step: "project-board-entered", visible: "已登录并看到系统端到端验证项目的任务看板", founder_review: "登录后的项目范围和新建任务入口是否清楚" });
    });

    await test.step("只通过可见表单创建人工任务", async () => {
      await page.getByRole("button", { name: "＋ 新建任务" }).click();
      await page.getByLabel("标题").fill(title);
      await page.getByLabel("任务目标").fill("验证浏览器操作真实穿过 Next、Panel、OC App 并落到 Task authority。");
      await page.getByLabel(/完成标准/).fill("任务可在刷新后重新找到\n状态变更与权威一致");
      await page.getByLabel(/执行补充/).fill("这是隔离 contract stack 的 synthetic 测试数据。");
      await checkpoint(page, testInfo, timeline, { case_id: "C020", step: "complete-manual-task-prepared", visible: "新建完整任务表单已填写目标、两条完成标准、人工推进方式与执行补充", founder_review: "创建前是否能一次看清完整任务需要交代的目标、验收和执行边界" });
      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${project}/tasks`, { timeout: MUTATION_RESPONSE_TIMEOUT });
      await page.getByRole("button", { name: "创建 Task" }).click();
      await settleMutation(created, 201, async () => {
        const authority = await authorityTask(page, title);
        return authority.active && authority.column === "Backlog";
      });
      await openBoard(page);
      const readyColumn = page.locator(".oc-m5-board > section").filter({ has: page.locator("header strong", { hasText: "就绪" }) });
      await expect(readyColumn.getByText(title, { exact: true })).toBeVisible();
      const authority = await authorityTask(page, title);
      taskId = authority.id;
      dagHref = `/?v=map&kind=tasks&task_view=dag&project=${encodeURIComponent(project)}&task=${taskId}&sel=${taskId}&task_scope=${encodeURIComponent(`project:${project}`)}`;
      expect(authority).toMatchObject({ active: true, column: "Backlog" });
      await checkpoint(page, testInfo, timeline, { case_id: "C020", step: "complete-manual-task-created", visible: "填写目标、完成标准和执行补充后，无上游依赖的人工任务出现在派生的就绪列", authority: { ...authority, derived_status: "ready" }, founder_review: "完整任务、就绪状态与简单卡片的信息层级是否容易理解" });
    });

    await test.step("从任务详情推进到进行中", async () => {
      await page.getByRole("button", { name: new RegExp(title) }).click();
      await expect(page.getByRole("heading", { name: title })).toBeVisible();
      const moved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${project}/tasks`, { timeout: MUTATION_RESPONSE_TIMEOUT });
      await page.getByRole("button", { name: "进行中", exact: true }).click();
      await settleMutation(moved, 200, async () => (await authorityTask(page, title)).column === "Work in progress");
      await openBoard(page);
      const runningColumn = page.locator(".oc-m5-board > section").filter({ has: page.locator("header strong", { hasText: "进行中" }) });
      await expect(runningColumn.getByText(title, { exact: true })).toBeVisible();
      const authority = await authorityTask(page, title);
      expect(authority).toMatchObject({ active: true, column: "Work in progress" });
      await checkpoint(page, testInfo, timeline, { case_id: "C021", step: "status-reconciled-with-authority", visible: "任务进入进行中列，并与 Kanboard authority 一致", authority, founder_review: "状态推进的反馈和当前列归属是否毫无歧义" });
    });

    await test.step("新浏览器会话重新登录后仍能看到权威状态", async () => {
      recoveryContext = await browser.newContext();
      const recovered = await recoveryContext.newPage();
      observeTransport(recovered, transport);
      await openBoard(recovered);
      const runningColumn = recovered.locator(".oc-m5-board > section").filter({ has: recovered.locator("header strong", { hasText: "进行中" }) });
      await expect(runningColumn.getByText(title, { exact: true })).toBeVisible();
      const authority = await authorityTask(recovered, title);
      await checkpoint(recovered, testInfo, timeline, { case_id: "C022", step: "new-browser-session-recovered", visible: "新浏览器会话重新登录后仍显示同一进行中任务", authority, founder_review: "跨会话恢复后是否能立即确认这是同一任务和真实状态" });
      await recoveryContext.close();
      recoveryContext = undefined;
    });

    await test.step("C024 创建可见上游任务，并在 DAG 添加、恢复和移除真实依赖", async () => {
      const upstreamTitle = `${title} · 上游验证`;
      await page.reload();
      await page.getByRole("button", { name: "＋ 新建任务" }).click();
      await page.getByLabel("标题").fill(upstreamTitle);
      await page.getByLabel("任务目标").fill("为根任务提供可追溯的上游发现。");
      await page.getByLabel(/完成标准/).fill("DAG 可以添加并移除此依赖");
      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${project}/tasks`, { timeout: MUTATION_RESPONSE_TIMEOUT });
      await page.getByRole("button", { name: "创建 Task" }).click();
      await settleMutation(created, 201, async () => (await authorityTask(page, upstreamTitle)).active);
      await openBoard(page);
      upstreamId = (await authorityTask(page, upstreamTitle)).id;

      // The card's accessible name starts with its project title; target the
      // exact visible Task title so the similarly prefixed upstream card is
      // never selected by accident.
      await page.locator(".oc-m5-board").getByText(title, { exact: true }).click();
      await page.getByRole("button", { name: /进入执行 DAG/ }).click();
      await expect(page.getByRole("heading", { name: "执行 DAG" })).toBeVisible();
      await page.getByLabel("上游 Task 编号").fill(upstreamId);
      const linked = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${project}/tasks`, { timeout: MUTATION_RESPONSE_TIMEOUT });
      await page.getByRole("button", { name: "添加上游" }).click();
      await settleMutation(linked, 200, () => authorityHasDependency(page, taskId, upstreamId));
      const twoNodes = page.getByRole("img", { name: /共 2 个节点/ });
      await enterTaskDag(page, dagHref, twoNodes);
      await page.reload({ waitUntil: "commit", timeout: 30_000 }).catch(() => undefined);
      await enterTaskDag(page, dagHref, twoNodes);
      await expect(page.locator(".oc-m5-task-relation").getByText(`#${upstreamId}`, { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, { case_id: "C024", step: "dependency-restored-after-refresh", visible: "两节点 DAG 与连线在整页刷新后仍存在，根任务详情同时显示直接上游编号", authority: { root_task_id: taskId, upstream_task_id: upstreamId, dependency_present: true }, founder_review: "图、直接上游和依赖关系是否用一致语言表达同一协作关系" });

      const unlinked = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${project}/tasks`, { timeout: MUTATION_RESPONSE_TIMEOUT });
      await page.getByRole("button", { name: `移除 Task ${upstreamId} 依赖` }).click();
      await settleMutation(unlinked, 200, async () => !(await authorityHasDependency(page, taskId, upstreamId)));
      await enterTaskDag(page, dagHref, page.getByText("没有依赖", { exact: true }));
      await checkpoint(page, testInfo, timeline, { case_id: "C024", step: "dependency-round-trip", visible: "DAG 依赖经添加、刷新恢复和移除形成闭环", authority: { root_task_id: taskId, upstream_task_id: upstreamId }, founder_review: "依赖的添加、恢复与移除是否让人始终看得懂 DAG 关系" });
    });

    await test.step("进入 DAG 查看协作上下文并归档", async () => {
      await page.reload();
      await expect(page.getByRole("heading", { name: "执行 DAG" })).toBeVisible();
      await expect(page.getByText("协作上下文")).toBeVisible();
      const createdAuthority = await authorityTask(page, title);
      const contextPanel = page.locator(".oc-m5-task-context");
      await expect(contextPanel).toBeVisible();
      await contextPanel.scrollIntoViewIfNeeded();
      await expect(contextPanel.getByText("事项说明", { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, { case_id: "C023", step: "task-context-summary-readable", visible: "执行 Task 详情列出事项说明、任务约定、上游交接、续做笔记、执行发现和验收证据的当前状态", authority: createdAuthority, founder_review: "Task Context 的材料分工、是否已产生以及与当前执行 Task 的关系是否容易理解" });
      await contextPanel.getByRole("button", { name: "在记忆中查看 →" }).click();
      await expect(page.getByRole("heading", { level: 1, name: "任务记录" })).toBeVisible();
      await expect(page.getByRole("heading", { name: title })).toBeVisible();
      await expect(page.locator(".oc-m6-task-record-index").getByRole("button", { name: new RegExp(`^ROOT #${taskId}\\b`) })).toBeVisible();
      const guide = page.locator(".oc-m6-task-record-guide");
      await expect(guide).toContainText("任务记录是本次执行材料，不会因为出现在 Memory 中就自动成为长期事实");
      await checkpoint(page, testInfo, timeline, { case_id: "C023", step: "task-record-root-located", visible: "任务记录按同一 Root Task 组织，列出当前执行节点与六类材料，并明确执行材料不会自动成为长期事实", authority: { ...createdAuthority, context_owner: "Memory task scope" }, founder_review: "从 DAG 跳转后，是否能先确认项目、Root Task、执行节点，以及任务记录与长期事实的边界" });
      await page.getByRole("button", { name: /事项说明/ }).click();
      const record = page.locator(".oc-m6-bound-reader");
      await expect(record.getByRole("heading", { name: "事项说明" })).toBeVisible();
      await expect(record).toContainText("验证浏览器操作真实穿过 Next、Panel、OC App 并落到 Task authority");
      await expect(record).toContainText("任务可在刷新后重新找到");
      await record.scrollIntoViewIfNeeded();
      await expect(record.getByRole("heading", { name: "事项说明" })).toBeInViewport();
      await checkpoint(page, testInfo, timeline, { case_id: "C023", step: "task-context-body-readable", visible: "从执行 DAG 经可见入口进入任务记录，并读到同一 Root Task 的事项说明目标与完成标准正文", authority: { ...createdAuthority, context_owner: "Memory task scope", document: "spec.md" }, founder_review: "从 DAG 到任务记录的跳转、Root 身份、正文来源与工作材料非长期事实边界是否清楚" });
      await enterTaskDag(page, dagHref, page.getByText("协作上下文", { exact: true }));
      const archived = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${project}/tasks`, { timeout: MUTATION_RESPONSE_TIMEOUT });
      await page.getByRole("button", { name: "归档", exact: true }).click();
      await settleMutation(archived, 200, async () => !(await authorityTask(page, title, createdAuthority.id)).active);
      const authority = await authorityTask(page, title, createdAuthority.id);
      expect(authority.active).toBe(false);
      await openBoard(page);
      await expect(page.getByRole("heading", { name: "任务看板" })).toBeVisible();
      await expect(page.locator(".oc-m5-board")).toBeVisible();
      await expect(page.getByText("正在读取任务看板")).toBeHidden();
      await expect(page.getByText(title, { exact: true })).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, { case_id: "C025", step: "archive-persisted", visible: "归档任务已从活动看板消失，authority 仍保留非活动记录", authority, founder_review: "归档的后果与活动看板的边界是否符合预期" });
    });

    await test.step("清理本 Journey 创建的上游任务", async () => {
      if (!upstreamId) return;
      const upstream = await authorityTask(page, `${title} · 上游验证`, upstreamId);
      if (!upstream.active) return;
      const response = await page.request.post(`/api/projects/${encodeURIComponent(project)}/tasks`, {
        data: { action: "archive", task_id: upstreamId },
      });
      expect(response.ok()).toBe(true);
      expect((await authorityTask(page, `${title} · 上游验证`, upstreamId)).active).toBe(false);
    });

    const expectedTransport = [
      expect.objectContaining({ method: "GET", path: "/api/tasks/board", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/api/tasks/dag", status: 200 }),
      expect.objectContaining({ method: "GET", path: `/api/projects/${project}/tasks/${taskId}/context`, status: 200 }),
    ];
    if (mode === "contract") {
      expectedTransport.push(expect.objectContaining({ method: "POST", path: `/api/projects/${project}/tasks`, status: 201 }));
    }
    if (!process.env.OC_E2E_SESSION_TOKEN) {
      expectedTransport.push(expect.objectContaining({ method: "POST", path: "/api/login", status: 200 }));
    }
    expect(transport).toEqual(expect.arrayContaining(expectedTransport));
  } finally {
    await closeContext(recoveryContext);
    await attachJourneyEvidence(testInfo, "J03", mode, timeline, transport);
  }
});
