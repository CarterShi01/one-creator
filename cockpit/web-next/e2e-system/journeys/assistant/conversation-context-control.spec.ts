import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona } from "../../support/persona";
import { registerOwnedResource } from "../../support/ownership";

type RuntimeSession = { readonly ref?: string; readonly context?: { readonly project?: string; readonly task_id?: string } };

function executionTarget(project: string, taskId: string, sessionRef: string): string {
  // This is a transport context (not a provider URL). It is composed solely
  // from the Task and Session returned by the OC runtime authority.
  return `execution://${project}/${taskId}/${sessionRef.replace(/^omnigent-session:\/\//, "")}`;
}

async function createLiveExecutionSite(page: import("@playwright/test").Page): Promise<string> {
  const project = persona.project;
  const runId = process.env.OC_E2E_RUN_ID;
  if (!runId) throw new Error("live conversation-control requires an owned E2E run");
  const title = `E2E 对话现场 ${runId.slice(-12)}`;
  await enter(page, `/?v=map&kind=projects&obj=${encodeURIComponent(`project:${project}`)}&ptab=work`, /.+/);
  await page.getByRole("button", { name: "＋ 新建任务" }).click();
  await page.getByLabel("标题").fill(title);
  await page.getByLabel("任务目标").fill([
    "这是 Founder 线上验收专用的对话控制执行现场。",
    "只报告当前进度和下一步；不得修改项目文件、Git 或外部系统。",
  ].join("\n"));
  await page.getByLabel("推进方式").selectOption("automatic");
  await page.getByLabel(/完成标准/).fill("创建一条可在 Cockpit 对话中读取与继续处理的真实执行现场。");
  await page.getByLabel(/执行补充/).fill("请只用中文简要说明现场状态，完成后停止。不要执行文件或外部系统写操作。");
  const created = page.waitForResponse((response) => response.request().method() === "POST"
    && new URL(response.url()).pathname === `/api/projects/${encodeURIComponent(project)}/tasks`, { timeout: 60_000 });
  await page.getByRole("button", { name: "创建 Task" }).click();
  const response = await created;
  expect(response.status()).toBe(201);
  const payload = await response.json() as { task?: { id?: string; execution?: { mode?: string } } };
  const taskId = String(payload.task?.id ?? "");
  expect(taskId, "Task authority must return its exact id").not.toBe("");
  expect(payload.task?.execution?.mode).toBe("automatic");
  registerOwnedResource({ kind: "task", ref: `task://${project}/${taskId}`, project, task_id: taskId });

  let sessionRef = "";
  await expect.poll(async () => {
    const runtime = await page.request.get("/api/runtime-center?limit=100", { timeout: 30_000 });
    if (!runtime.ok()) return "";
    const center = await runtime.json() as { sessions?: RuntimeSession[] };
    sessionRef = String(center.sessions?.find((item) => item.context?.project === project && item.context?.task_id === taskId)?.ref ?? "");
    return sessionRef;
  }, {
    timeout: 180_000,
    intervals: [1_000, 2_000, 5_000, 10_000],
    message: "等待自动 Task 在 Runtime Center 创建真实 Session",
  }).not.toBe("");
  registerOwnedResource({ kind: "runtime-session", ref: sessionRef, project, task_id: taskId });
  const target = executionTarget(project, taskId, sessionRef);
  const origin = new URL(page.url()).origin;
  registerOwnedResource({
    kind: "task", ref: `task://${project}/${taskId}`, project, task_id: taskId,
    experience_link: `${origin}/?v=chat&assistant_target=${encodeURIComponent(target)}`,
  });
  return target;
}

test("J13 Founder 从 PC 对话携带消息或执行现场上下文进入同一 Resident 控制面", journey({
  id: "J13", area: "assistant", risk: "critical", cases: ["C120", "C121"],
  modes: ["contract", "full"], evidence: "deployed",
}), async ({ page }, testInfo) => {
  test.setTimeout(mode === "full" ? 300_000 : 150_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  let target = "";

  try {
    // Full mode first creates a real Task and waits for its provider-backed
    // Runtime Session. Contract retains its deterministic no-cost fixture.
    target = mode === "full"
      ? await createLiveExecutionSite(page)
      : "execution://system-e2e/task-2/session-1";
    await test.step("C120 深链保留执行上下文，并以同一 Resident 会话入口开始", async () => {
      await enter(page, `/?v=chat&assistant_target=${encodeURIComponent(target)}`, "Resident Hermes");
      await page.getByRole("button", { name: "＋ 新会话" }).click();
      await expect(page).toHaveURL(new RegExp(`assistant_target=${encodeURIComponent(target).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`));
      const context = page.getByRole("complementary", { name: "当前对话上下文" });
      await expect(context).toContainText("执行现场 · system-e2e · task-2");
      await expect(context.getByText(target, { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C120", step: "execution-context-preserved-in-resident-entry",
        visible: "PC 对话深链保留 execution target；没有跳到另一套聊天或运行中心状态。",
        authority: { context_ref: target, conversation_owner: "Resident Hermes", copied_execution_transcript: false },
        founder_review: "从一个现场转入对话时，上下文是否明确且仍可回到同一连续对话能力。",
      });
    });

    await test.step("C121 首轮提交把 target 交给 Resident，而不是浏览器本地处理", async () => {
      const composer = page.getByLabel("给 Resident Hermes 发消息");
      await composer.fill("请读取现场进度，并说明下一步可执行操作。");
      const sent = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/assistant/turns");
      await page.getByRole("button", { name: "发送" }).click();
      const request = (await sent).request();
      const body = request.postDataJSON() as { context_ref?: string };
      expect(body.context_ref).toBe(target);
      await expect(page.getByRole("complementary", { name: "当前对话上下文" })).toContainText(target);
      await expect(page.getByText("这条会话不存在，或当前身份不可见。")).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C121", step: "target-delivered-to-shared-resident-command-path",
        visible: "首轮对话请求携带 execution context，后续控制由 Resident 经 OC MCP 处理。",
        authority: { transport: "/api/assistant/turns", context_ref: target, command_owner: "OC MCP / Hands" },
        founder_review: "PC 与手机是否共享同一对话控制路径，而非各自拼接一套现场操作。",
      });
    });
  } finally {
    await attachJourneyEvidence(testInfo, "J13", mode, timeline, transport);
  }
});
