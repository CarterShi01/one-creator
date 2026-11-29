import { expect, test, type BrowserContext, type Page, type Response } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona, reloadVerified } from "../../support/persona";
import { enterTaskDag } from "../../support/task-dag";

const project = persona.project;
const MUTATION_RESPONSE_TIMEOUT = 60_000;

async function openBoard(page: Page): Promise<void> {
  await enter(page, `/?v=work&project=${encodeURIComponent(project)}`, "工作");
  // 工作 has one first screen, the board; the graph is a state of an opened Task.
  await expect(page.locator(".oc-m5-board")).toBeVisible();
}

async function authorityTask(page: Page, title: string, knownId?: string): Promise<{ id: string; active: boolean; column: string }> {
  // OC owns Work, so both modes read the same authority the product writes:
  // the OC App Work API, never a provider behind it.
  type AuthorityBody = {
    id?: string; title?: string; status?: string;
    tasks?: Array<{ id: string; title: string; status: string }>;
  };
  let task: AuthorityBody | undefined;
  await expect.poll(async () => {
    try {
      const response = knownId
        ? await page.request.get(`/v1/work/task?project=${encodeURIComponent(project)}&task_id=${knownId}`, { timeout: 30_000 })
        : await page.request.get(`/v1/work/tasks?project=${encodeURIComponent(project)}&limit=100`, { timeout: 30_000 });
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

/** A command of the resource page's ribbon (功能区). */
function ribbon(page: Page, title: string) {
  return page.getByRole("toolbar", { name: "功能区" }).getByRole("button", { name: title, exact: true });
}

function boardColumn(page: Page, label: string) {
  return page.locator(".oc-m5-board > section").filter({ has: page.locator("header strong", { hasText: label }) });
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
  const response = await page.request.get(`/v1/work/task?project=${encodeURIComponent(project)}&task_id=${taskId}`, { timeout: 30_000 });
  if (!response.ok()) return false;
  const task = await response.json() as { dependencies?: string[] };
  return (task.dependencies ?? []).includes(dependencyId);
}

test("J03 人工任务从创建、推进、跨会话恢复到归档形成真实闭环", journey({
  id: "J03", area: "work", risk: "critical", cases: ["C020", "C021", "C022", "C023", "C024", "C025"], smoke: true, modes: ["contract", "full"], evidence: "deployed",
}), async ({ page, browser }, testInfo) => {
  test.setTimeout(600_000);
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
      await expect(page.getByRole("combobox", { name: "项目" })).toContainText("系统端到端验证");
      await checkpoint(page, testInfo, timeline, { case_id: "C020", step: "project-board-entered", visible: "已登录并看到系统端到端验证项目的任务看板", founder_review: "登录后的项目范围和新建任务入口是否清楚" });
    });

    await test.step("只通过可见表单创建人工任务", async () => {
      await ribbon(page, "新建任务").click();
      await page.getByLabel("标题").fill(title);
      await page.getByLabel("任务目标").fill("验证浏览器操作真实穿过 Next、OC App 并落到 Task authority。");
      await page.getByLabel(/完成标准/).fill("任务可在刷新后重新找到\n状态变更与权威一致");
      await page.getByLabel(/执行补充/).fill("这是隔离 contract stack 的 synthetic 测试数据。");
      await checkpoint(page, testInfo, timeline, { case_id: "C020", step: "complete-manual-task-prepared", visible: "新建完整任务表单已填写目标、两条完成标准、人工推进方式与执行补充", founder_review: "创建前是否能一次看清完整任务需要交代的目标、验收和执行边界" });
      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/work/tasks", { timeout: MUTATION_RESPONSE_TIMEOUT });
      await page.getByRole("button", { name: "记下这件事", exact: true }).click();
      await settleMutation(created, 201, async () => {
        const authority = await authorityTask(page, title);
        return authority.active && authority.column === "Backlog";
      });
      await openBoard(page);
      await expect(boardColumn(page, "可以开始").getByText(title, { exact: true })).toBeVisible();
      const authority = await authorityTask(page, title);
      taskId = authority.id;
      dagHref = `/?v=work&work_view=dag&project=${encodeURIComponent(project)}&task=${taskId}`;
      expect(authority).toMatchObject({ active: true, column: "Backlog" });
      await checkpoint(page, testInfo, timeline, { case_id: "C020", step: "complete-manual-task-created", visible: "填写目标、完成标准和执行补充后，无上游依赖的人工任务出现在派生的「可以开始」列", authority: { ...authority, derived_status: "ready" }, founder_review: "完整任务、可以开始状态与简单卡片的信息层级是否容易理解" });
    });

    await test.step("从任务详情推进到进行中", async () => {
      await page.locator(".oc-m5-board").getByText(title, { exact: true }).click();
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      const moved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/work/tasks/move", { timeout: MUTATION_RESPONSE_TIMEOUT });
      await ribbon(page, "改状态").click();
      await page.getByRole("dialog", { name: "改状态" }).getByRole("button", { name: "进行中", exact: true }).click();
      await settleMutation(moved, 200, async () => (await authorityTask(page, title)).column === "Work in progress");
      await openBoard(page);
      await expect(boardColumn(page, "进行中").getByText(title, { exact: true })).toBeVisible();
      const authority = await authorityTask(page, title);
      expect(authority).toMatchObject({ active: true, column: "Work in progress" });
      await checkpoint(page, testInfo, timeline, { case_id: "C021", step: "status-reconciled-with-authority", visible: "任务进入进行中列，并与 OC Work authority 一致", authority, founder_review: "状态推进的反馈和当前列归属是否毫无歧义" });
    });

    await test.step("新浏览器会话重新登录后仍能看到权威状态", async () => {
      recoveryContext = await browser.newContext();
      const recovered = await recoveryContext.newPage();
      observeTransport(recovered, transport);
      await openBoard(recovered);
      await expect(boardColumn(recovered, "进行中").getByText(title, { exact: true })).toBeVisible();
      const authority = await authorityTask(recovered, title);
      await checkpoint(recovered, testInfo, timeline, { case_id: "C022", step: "new-browser-session-recovered", visible: "新浏览器会话重新登录后仍显示同一进行中任务", authority, founder_review: "跨会话恢复后是否能立即确认这是同一任务和真实状态" });
      await recoveryContext.close();
      recoveryContext = undefined;
    });

    await test.step("C024 创建可见上游任务，在任务详情添加依赖，在依赖图恢复，再移除", async () => {
      const upstreamTitle = `${title} · 上游验证`;
      await reloadVerified(page);
      await ribbon(page, "新建任务").click();
      await page.getByLabel("标题").fill(upstreamTitle);
      await page.getByLabel("任务目标").fill("为根任务提供可追溯的上游发现。");
      await page.getByLabel(/完成标准/).fill("DAG 可以添加并移除此依赖");
      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/work/tasks", { timeout: MUTATION_RESPONSE_TIMEOUT });
      await page.getByRole("button", { name: "记下这件事", exact: true }).click();
      await settleMutation(created, 201, async () => (await authorityTask(page, upstreamTitle)).active);
      await openBoard(page);
      upstreamId = (await authorityTask(page, upstreamTitle)).id;

      // The card's accessible name starts with its project title; target the
      // exact visible Task title so the similarly prefixed upstream card is
      // never selected by accident.
      await page.locator(".oc-m5-board").getByText(title, { exact: true }).click();
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      // Prerequisites are part of the plan boundary. Release the running
      // manual Task before editing them, then resume it after the round trip.
      const released = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/work/tasks/move", { timeout: MUTATION_RESPONSE_TIMEOUT });
      await ribbon(page, "改状态").click();
      await page.getByRole("dialog", { name: "改状态" }).getByRole("button", { name: "待办", exact: true }).click();
      await settleMutation(released, 200, async () => (await authorityTask(page, title)).column === "Backlog");
      // 要先完成: the upstream number is typed into the Task's own facts and submitted with Enter.
      await page.getByLabel("上游 Task 编号").fill(upstreamId);
      const linked = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/work/dependencies/add", { timeout: MUTATION_RESPONSE_TIMEOUT });
      await page.getByLabel("上游 Task 编号").press("Enter");
      await settleMutation(linked, 200, () => authorityHasDependency(page, taskId, upstreamId));
      // An independent upstream affair remains outside this affair's member
      // graph. The graph therefore has one member node and names the boundary
      // prerequisite separately instead of pretending it belongs to the work.
      const oneNode = page.getByRole("img", { name: /共 1 个节点/ });
      const independent = page.locator('[aria-label="独立前置"]');
      await enterTaskDag(page, dagHref, oneNode);
      await expect(independent).toContainText(upstreamTitle);
      await reloadVerified(page, { waitUntil: "commit", timeout: 30_000 }).catch(() => undefined);
      await enterTaskDag(page, dagHref, oneNode);
      await expect(independent).toContainText(upstreamTitle);
      // Opening the root in the graph shows its direct upstream next to the graph.
      await enterTaskDag(page, `${dagHref}&sel=${taskId}`, page.getByRole("heading", { level: 1, name: title }));
      await expect(page.locator(".oc-work-deps")).toContainText(`#${upstreamId}`);
      await checkpoint(page, testInfo, timeline, { case_id: "C024", step: "dependency-restored-after-refresh", visible: "本事项的一节点 DAG 与独立前置在整页刷新后仍存在，根任务详情同时显示直接上游编号", authority: { root_task_id: taskId, upstream_task_id: upstreamId, dependency_present: true }, founder_review: "事项成员图、独立前置和直接上游是否用一致语言表达同一协作关系" });

      const unlinked = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/work/dependencies/remove", { timeout: MUTATION_RESPONSE_TIMEOUT });
      await page.getByRole("button", { name: `移除 Task ${upstreamId} 依赖` }).click();
      await settleMutation(unlinked, 200, async () => !(await authorityHasDependency(page, taskId, upstreamId)));
      await expect(page.locator(".oc-work-deps")).not.toContainText(`#${upstreamId}`);
      await enterTaskDag(page, dagHref, page.getByRole("img", { name: /共 1 个节点/ }));
      await expect(page.locator('[aria-label="独立前置"]')).toHaveCount(0);
      await enterTaskDag(page, `${dagHref}&sel=${taskId}`, page.getByRole("heading", { level: 1, name: title }));
      const resumed = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/work/tasks/move", { timeout: MUTATION_RESPONSE_TIMEOUT });
      await ribbon(page, "改状态").click();
      await page.getByRole("dialog", { name: "改状态" }).getByRole("button", { name: "进行中", exact: true }).click();
      await settleMutation(resumed, 200, async () => (await authorityTask(page, title)).column === "Work in progress");
      await checkpoint(page, testInfo, timeline, { case_id: "C024", step: "dependency-round-trip", visible: "DAG 依赖经添加、刷新恢复和移除形成闭环", authority: { root_task_id: taskId, upstream_task_id: upstreamId }, founder_review: "依赖的添加、恢复与移除是否让人始终看得懂 DAG 关系" });
    });

    await test.step("在依赖图里打开任务，查看协作材料并归档", async () => {
      await enterTaskDag(page, `${dagHref}&sel=${taskId}`, page.getByRole("heading", { level: 1, name: title }));
      await expect(page.getByRole("heading", { name: /协作材料/ })).toBeVisible();
      const createdAuthority = await authorityTask(page, title);
      const contextPanel = page.locator(".oc-m5-task-context");
      await expect(contextPanel).toBeVisible();
      await contextPanel.scrollIntoViewIfNeeded();
      await expect(contextPanel.getByText("事项说明", { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, { case_id: "C023", step: "task-context-summary-readable", visible: "执行 Task 详情列出事项说明、任务约定、上游交接、续做笔记、执行发现和验收证据的当前状态", authority: createdAuthority, founder_review: "Task Context 的材料分工、是否已产生以及与当前执行 Task 的关系是否容易理解" });
      await expect(page.getByText("协作材料，随执行自动流转", { exact: true })).toBeVisible();
      // A manual Task nobody has claimed shows how to hand it to an Agent; OC starts no session.
      const leasePanel = page.getByRole("region", { name: "Agent 执行" });
      await expect(leasePanel).toBeVisible();
      await expect(leasePanel).toContainText("尚未被任何 Agent 领取");
      await expect(leasePanel.getByRole("button", { name: "停止" })).toHaveCount(0);
      const archived = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/work/tasks/archive", { timeout: MUTATION_RESPONSE_TIMEOUT });
      await ribbon(page, "归档").click();
      await page.getByRole("alertdialog").getByRole("button", { name: "归档", exact: true }).click();
      await settleMutation(archived, 200, async () => !(await authorityTask(page, title, createdAuthority.id)).active);
      const authority = await authorityTask(page, title, createdAuthority.id);
      expect(authority.active).toBe(false);
      await openBoard(page);
      await expect(page.getByRole("navigation", { name: "工作视图" })).toHaveCount(0);
      await expect(page.getByText("正在读取本列…")).toHaveCount(0);
      await expect(page.getByText(title, { exact: true })).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, { case_id: "C025", step: "archive-persisted", visible: "归档任务已从活动看板消失，authority 仍保留非活动记录", authority, founder_review: "归档的后果与活动看板的边界是否符合预期" });
    });

    await test.step("清理本 Journey 创建的上游任务", async () => {
      if (!upstreamId) return;
      const upstream = await authorityTask(page, `${title} · 上游验证`, upstreamId);
      if (!upstream.active) return;
      const response = await page.request.post("/v1/work/tasks/archive", {
        data: { project, task_id: upstreamId },
        // OC App rejects cookie-authenticated writes without a same-origin proof.
        headers: { origin: new URL(page.url()).origin },
      });
      expect(response.ok()).toBe(true);
      expect((await authorityTask(page, `${title} · 上游验证`, upstreamId)).active).toBe(false);
    });

    const expectedTransport = [
      expect.objectContaining({ method: "GET", path: "/v1/work/board", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/v1/work/dag", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/v1/work/context", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/v1/work/lease", status: 200 }),
    ];
    if (mode === "contract") {
      expectedTransport.push(expect.objectContaining({ method: "POST", path: "/v1/work/tasks", status: 201 }));
    }
    expect(transport).toEqual(expect.arrayContaining(expectedTransport));
  } finally {
    await closeContext(recoveryContext);
    await attachJourneyEvidence(testInfo, "J03", mode, timeline, transport);
  }
});
