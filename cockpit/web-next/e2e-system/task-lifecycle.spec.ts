import { expect, test, type BrowserContext, type Page, type TestInfo } from "@playwright/test";
import { writeFile } from "node:fs/promises";

const mode = process.env.OC_E2E_MODE ?? "contract";
const user = process.env.OC_E2E_USER ?? "e2e-owner";
const password = process.env.OC_E2E_PASSWORD ?? "local-system-fixture-password";
const project = process.env.OC_E2E_PROJECT ?? "system-e2e";
const providerPort = process.env.OC_SYSTEM_E2E_PROVIDER_PORT ?? "5391";

interface TimelineEntry {
  readonly step: string;
  readonly at: string;
  readonly page_url: string;
  readonly visible: string;
  readonly authority?: { readonly id: string; readonly active: boolean; readonly column: string };
}

interface TransportEntry {
  readonly method: string;
  readonly path: string;
  readonly status: number;
}

function recordTransport(page: Page, entries: TransportEntry[]): void {
  page.on("response", (response) => {
    const request = response.request();
    const url = new URL(response.url());
    if (!url.pathname.startsWith("/api/")) return;
    entries.push({ method: request.method(), path: url.pathname, status: response.status() });
  });
}

async function login(page: Page): Promise<void> {
  await page.getByLabel("用户名").fill(user);
  await page.getByLabel("密码").fill(password);
  await page.getByRole("button", { name: "进入 Cockpit" }).click();
  await expect(page.getByRole("heading", { name: "任务看板" })).toBeVisible();
}

async function openBoard(page: Page): Promise<void> {
  await page.goto(`/?v=map&kind=tasks&task_view=board&project=${encodeURIComponent(project)}`);
  if (await page.getByLabel("用户名").isVisible().catch(() => false)) await login(page);
  else await expect(page.getByRole("heading", { name: "任务看板" })).toBeVisible();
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

  const response = knownId
    ? await page.request.get(`/api/projects/${encodeURIComponent(project)}/tasks/${knownId}`)
    : await page.request.get(`/api/projects/${encodeURIComponent(project)}/tasks`);
  expect(response.ok()).toBe(true);
  const body = await response.json() as {
    id?: string; title?: string; status?: string;
    tasks?: Array<{ id: string; title: string; status: string }>;
  };
  const task = knownId ? body : body.tasks?.find((item) => item.title === title);
  expect(task, `OC authority projection must contain ${title}`).toBeTruthy();
  const status = String(task!.status ?? "");
  const columns: Record<string, string> = {
    todo: "Backlog", ready: "Backlog", running: "Work in progress",
    blocked: "Blocked", done: "Done", archived: "Archived",
  };
  return { id: String(task!.id), active: status !== "archived", column: columns[status] ?? status };
}

async function evidence(page: Page, testInfo: TestInfo, timeline: TimelineEntry[], step: string,
                        visible: string, authority?: TimelineEntry["authority"]): Promise<void> {
  const filename = `${String(timeline.length + 1).padStart(2, "0")}-${step}.png`;
  const path = testInfo.outputPath(filename);
  await page.screenshot({ path, fullPage: true });
  await testInfo.attach(filename, { path, contentType: "image/png" });
  timeline.push({ step, at: new Date().toISOString(), page_url: page.url(), visible, ...(authority ? { authority } : {}) });
}

async function closeContext(context: BrowserContext | undefined): Promise<void> {
  if (context) await context.close();
}

test("P01 人工任务从创建、推进、跨会话恢复到归档形成真实闭环", async ({ page, browser }, testInfo) => {
  const title = mode === "full"
    ? `真人路径：Cockpit Next 系统 E2E ${Date.now()}`
    : "真人路径：交付 Cockpit Next 系统 E2E";
  const timeline: TimelineEntry[] = [];
  const transport: TransportEntry[] = [];
  let recoveryContext: BrowserContext | undefined;
  let taskId = "";
  recordTransport(page, transport);

  try {
    await test.step("登录并看到隔离项目的真实任务看板", async () => {
      await openBoard(page);
      await expect(page.getByRole("combobox", { name: "项目范围" })).toHaveValue(project);
      await evidence(page, testInfo, timeline, "login", "已登录并看到系统端到端验证项目的任务看板");
    });

    await test.step("只通过可见表单创建人工任务", async () => {
      await page.getByRole("button", { name: "＋ 新建任务" }).click();
      await page.getByLabel("标题").fill(title);
      await page.getByLabel("任务目标").fill("验证浏览器操作真实穿过 Next、Panel、OC App 并落到 Task authority。");
      await page.getByLabel(/完成标准/).fill("任务可在刷新后重新找到\n状态变更与权威一致");
      await page.getByLabel(/执行补充/).fill("这是隔离 contract stack 的 synthetic 测试数据。");
      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${project}/tasks`);
      await page.getByRole("button", { name: "创建 Task" }).click();
      expect((await created).status()).toBe(201);
      await expect(page.getByRole("button", { name: new RegExp(title) })).toBeVisible();
      const authority = await authorityTask(page, title);
      taskId = authority.id;
      expect(authority).toMatchObject({ active: true, column: "Backlog" });
      await evidence(page, testInfo, timeline, "created", "新任务出现在待办列", authority);
    });

    await test.step("从任务详情推进到进行中", async () => {
      await page.getByRole("button", { name: new RegExp(title) }).click();
      await expect(page.getByRole("heading", { name: title })).toBeVisible();
      const moved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${project}/tasks`);
      await page.getByRole("button", { name: "进行中", exact: true }).click();
      expect((await moved).status()).toBe(200);
      const runningColumn = page.locator(".oc-m5-board > section").filter({ has: page.locator("header strong", { hasText: "进行中" }) });
      await expect(runningColumn.getByText(title, { exact: true })).toBeVisible();
      const authority = await authorityTask(page, title);
      expect(authority).toMatchObject({ active: true, column: "Work in progress" });
      await evidence(page, testInfo, timeline, "running", "任务进入进行中列", authority);
    });

    await test.step("新浏览器会话重新登录后仍能看到权威状态", async () => {
      recoveryContext = await browser.newContext();
      const recovered = await recoveryContext.newPage();
      recordTransport(recovered, transport);
      await openBoard(recovered);
      const runningColumn = recovered.locator(".oc-m5-board > section").filter({ has: recovered.locator("header strong", { hasText: "进行中" }) });
      await expect(runningColumn.getByText(title, { exact: true })).toBeVisible();
      const authority = await authorityTask(recovered, title);
      await evidence(recovered, testInfo, timeline, "new-session", "新会话重新登录后仍显示进行中", authority);
      await recoveryContext.close();
      recoveryContext = undefined;
    });

    await test.step("进入 DAG 查看协作上下文并归档", async () => {
      await page.reload();
      await expect(page.getByRole("button", { name: new RegExp(title) })).toBeVisible();
      await page.getByRole("button", { name: new RegExp(title) }).click();
      await page.getByRole("button", { name: /进入执行 DAG/ }).click();
      await expect(page.getByRole("heading", { name: "执行 DAG" })).toBeVisible();
      await expect(page.getByText("协作上下文")).toBeVisible();
      const createdAuthority = await authorityTask(page, title);
      const archived = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/${project}/tasks`);
      await page.getByRole("button", { name: "归档", exact: true }).click();
      expect((await archived).status()).toBe(200);
      const authority = await authorityTask(page, title, createdAuthority.id);
      expect(authority.active).toBe(false);
      await page.goto(`/?v=map&kind=tasks&task_view=board&project=${encodeURIComponent(project)}`);
      await expect(page.getByRole("heading", { name: "任务看板" })).toBeVisible();
      await expect(page.locator(".oc-m5-board")).toBeVisible();
      await expect(page.getByText("正在读取任务看板")).toBeHidden();
      await expect(page.getByText(title, { exact: true })).toHaveCount(0);
      await evidence(page, testInfo, timeline, "archived", "归档任务已从活动看板消失", authority);
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "POST", path: "/api/login", status: 200 }),
      expect.objectContaining({ method: "POST", path: `/api/projects/${project}/tasks`, status: 201 }),
      expect.objectContaining({ method: "GET", path: "/api/tasks/board", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/api/tasks/dag", status: 200 }),
      expect.objectContaining({ method: "GET", path: `/api/projects/${project}/tasks/${taskId}/context`, status: 200 }),
    ]));
  } finally {
    await closeContext(recoveryContext);
    const timelinePath = testInfo.outputPath("timeline.json");
    await writeFile(timelinePath, `${JSON.stringify({
      schema_version: "oc.system-e2e-timeline/1",
      journey: "P01",
      mode,
      timeline,
      transport,
    }, null, 2)}\n`, "utf8");
    await testInfo.attach("timeline.json", { path: timelinePath, contentType: "application/json" });
  }
});
