import { expect, test, type Page, type TestInfo } from "@playwright/test";
import type { RuntimeCenterPage } from "@oc/contract/runtime-center";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";
import { requiredRealEnv } from "../../support/real-runtime";

interface AutomaticReceipt {
  readonly project: string;
  readonly taskId: string;
  readonly title: string;
  readonly marker: string;
  readonly runnerRef: string;
  readonly machineRef: string;
  readonly sessionRef: string;
  readonly attemptId: string;
}

async function runAutomaticTask(
  page: Page,
  testInfo: TestInfo,
  timeline: JourneyCheckpoint[],
  target: { project: string; runnerRef: string; machineRef: string; label: string; caseId: "C111" | "C112" },
): Promise<AutomaticReceipt> {
  const marker = `OC_AUTO_${target.label.toUpperCase()}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
  const title = `Full E2E ${target.label} Pi 自动闭环 ${marker.slice(-6)}`;
  await enter(page, `/?v=map&kind=projects&obj=${encodeURIComponent(`project:${target.project}`)}&ptab=work`, /.+/);
  await page.getByRole("button", { name: "＋ 新建任务" }).click();
  await page.getByLabel("标题").fill(title);
  await page.getByLabel("任务目标").fill([
    "这是 One Creator Full E2E 的真实自动任务。不要修改项目文件。",
    `读取当前 Task Context，并通过 OC MCP 发布执行发现，发现中必须包含 ${marker}。`,
  ].join("\n"));
  await page.getByLabel("推进方式").selectOption("automatic");
  await page.getByLabel(/完成标准/).fill([
    `执行发现包含 ${marker}`,
    "只形成一个 Attempt 和一个 automatic Session",
    "逐条发布验收结果，最终包含精确行 OC-ACCEPTANCE: PASS",
  ].join("\n"));
  await page.getByLabel(/执行补充/).fill("使用已注入的 oc-app MCP 完成 findings 与 acceptance 发布；完成后停止，不操作 Git。 ");
  await expect(page.getByText("创建后由这个项目的默认机器与 Agent 自动执行。", { exact: true })).toBeVisible();
  const created = page.waitForResponse((response) => response.request().method() === "POST"
    && new URL(response.url()).pathname === `/api/projects/${target.project}/tasks`);
  await page.getByRole("button", { name: "创建 Task" }).click();
  const createResponse = await created;
  expect(createResponse.status()).toBe(201);
  const payload = await createResponse.json() as { task?: { id?: string; execution?: { mode?: string } } };
  const taskId = String(payload.task?.id ?? "");
  expect(taskId).not.toBe("");
  expect(payload.task?.execution?.mode).toBe("automatic");

  await page.getByRole("button", { name: new RegExp(title) }).click();
  await page.getByRole("button", { name: /进入执行 DAG/ }).click();
  await expect(page.getByText(`执行 TASK #${taskId}`, { exact: false })).toBeVisible({ timeout: 30_000 });

  let center: RuntimeCenterPage | undefined;
  await expect.poll(async () => {
    const task = await page.request.get(`/api/projects/${encodeURIComponent(target.project)}/tasks/${taskId}`);
    if (!task.ok() || (await task.json() as { status?: string }).status !== "done") return false;
    const runtime = await page.request.get("/api/runtime-center?limit=100");
    if (!runtime.ok()) return false;
    center = await runtime.json() as RuntimeCenterPage;
    const session = center.sessions.find((item) => item.context.project === target.project && item.context.task_id === taskId);
    const attempts = center.attempts.filter((item) => item.project === target.project && item.task_id === taskId);
    return Boolean(session && session.binding?.origin === "automation" && session.machine_ref === target.machineRef
      && session.attempt?.runner_ref === target.runnerRef && session.attempt?.outcome === "succeeded" && attempts.length === 1);
  }, { timeout: 600_000, intervals: [3_000, 5_000, 10_000] }).toBe(true);

  await expect.poll(async () => {
    await page.reload({ waitUntil: "domcontentloaded" }).catch(() => undefined);
    return page.getByText("自动执行 · 已完成", { exact: true }).isVisible().catch(() => false);
  }, {
    timeout: 180_000,
    intervals: [2_000, 5_000, 10_000],
    message: "权威状态完成后，Cockpit 页面应能从瞬时连接故障中恢复并呈现完成状态",
  }).toBe(true);
  await expect(page.locator(".oc-m5-execution-stats span").filter({ hasText: "Attempts" })).toContainText("1");
  await expect(page.locator(".oc-m5-execution-stats span").filter({ hasText: "Sessions" })).toContainText("1");
  const findings = page.locator(".oc-m5-task-context details").filter({ hasText: "执行发现" });
  await findings.locator("summary").click();
  await expect(findings).toContainText(marker);
  const acceptance = page.locator(".oc-m5-task-context details").filter({ hasText: "验收证据" });
  await acceptance.locator("summary").click();
  await expect(acceptance).toContainText("OC-ACCEPTANCE: PASS");

  const session = center!.sessions.find((item) => item.context.project === target.project && item.context.task_id === taskId)!;
  const attempt = center!.attempts.find((item) => item.project === target.project && item.task_id === taskId)!;
  await checkpoint(page, testInfo, timeline, {
    case_id: target.caseId, step: `${target.label}-automatic-real-agent`,
    visible: `${target.label} Pi 自动 Task 经真实 Prefect Attempt 与 Session 完成，并显示模型发布的 findings 与 PASS 验收`,
    authority: { project: target.project, task_id: taskId, runner_ref: target.runnerRef, machine_ref: target.machineRef,
      attempt_id: attempt.attempt_id, session_ref: session.ref, attempts: 1, sessions: 1, outcome: "succeeded" },
    founder_review: `${target.label} 的自动任务落点、执行过程、证据与完成状态是否可信，是否存在静默换机`,
  });

  return { project: target.project, taskId, title, marker, runnerRef: target.runnerRef, machineRef: target.machineRef,
    sessionRef: session.ref, attemptId: attempt.attempt_id };
}

test("J12 Founder 从两个项目发起跨机器真实 Pi 自动 Task 并验收", journey({
  id: "J12", area: "automation", risk: "critical", cases: ["C110", "C111", "C112", "C113"],
  modes: ["full"], evidence: "real-agent",
}), async ({ page }, testInfo) => {
  test.skip(mode !== "full", "J12 deliberately has no mock substitute");
  test.setTimeout(1_500_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const targets = [
    { label: "beijing", project: requiredRealEnv("OC_E2E_BEIJING_PROJECT"), runnerRef: requiredRealEnv("OC_E2E_BEIJING_RUNNER"), machineRef: "machine://beijing-public-host", caseId: "C111" as const },
    { label: "singapore", project: requiredRealEnv("OC_E2E_SINGAPORE_PROJECT"), runnerRef: requiredRealEnv("OC_E2E_SINGAPORE_RUNNER"), machineRef: "machine://l3-host", caseId: "C112" as const },
  ];
  const receipts: AutomaticReceipt[] = [];
  observeTransport(page, transport);
  try {
    await test.step("C110 两个项目的自动化路由必须预先精确绑定到两台 Pi 机器", async () => {
      await enter(page, "/?v=workbench&runtime_view=resources", "运行配置");
      const response = await page.request.get("/api/runtime-center?limit=100");
      expect(response.ok()).toBe(true);
      const center = await response.json() as RuntimeCenterPage;
      for (const target of targets) {
        const policy = center.projects.find((item) => item.project === target.project);
        const runner = center.runners.find((item) => item.runner_ref === target.runnerRef);
        expect(policy).toMatchObject({ enabled: true, default_runner_ref: target.runnerRef, workspace: { machine_ref: target.machineRef, verification: "confirmed" } });
        expect(runner).toMatchObject({ status: "enabled", availability: "ready", machine_ref: target.machineRef, resolved_agent_harness: "pi" });
      }
      await checkpoint(page, testInfo, timeline, {
        case_id: "C110", step: "two-project-routes-ready", visible: "运行配置显示北京与新加坡项目各自绑定 confirmed Workspace 和 ready Pi 执行位",
        authority: { routes: targets.map(({ project, runnerRef, machineRef }) => ({ project, runner_ref: runnerRef, machine_ref: machineRef })) },
        founder_review: "在花费真实模型费用前，项目 → Workspace → Machine → Agent 的路由是否明确可审查",
      });
    });

    for (const target of targets) receipts.push(await runAutomaticTask(page, testInfo, timeline, target));

    await test.step("C113 两条链都必须是模型语义证据驱动完成且没有重复派发", async () => {
      expect(receipts).toHaveLength(2);
      expect(new Set(receipts.map((item) => item.sessionRef)).size).toBe(2);
      expect(new Set(receipts.map((item) => item.attemptId)).size).toBe(2);
      await enter(page, "/?v=workbench&runtime_view=schedules", "自动化现场");
      for (const receipt of receipts) await expect(page.getByText(`#${receipt.taskId}`, { exact: false }).first()).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C113", step: "cross-machine-automation-reconciled", visible: "自动化现场同时呈现两条 succeeded 实机链路，每个 Task 恰好一个 Attempt 与一个 Session",
        authority: { runs: receipts.map(({ project, taskId, runnerRef, machineRef, sessionRef, attemptId }) => ({ project, task_id: taskId, runner_ref: runnerRef, machine_ref: machineRef, session_ref: sessionRef, attempt_id: attemptId })) },
        founder_review: "跨机器自动执行的最终台账是否能从 Task 回到 Attempt、Session、Runner 和 Machine",
      });
    });

    await test.step("只通过项目页面归档本轮创建的两个 Task", async () => {
      for (const receipt of receipts) {
        await page.goto(`/?v=map&kind=projects&obj=${encodeURIComponent(`project:${receipt.project}`)}&ptab=work&task=${encodeURIComponent(receipt.taskId)}`);
        await expect(page.getByRole("heading", { name: receipt.title })).toBeVisible({ timeout: 30_000 });
        const archived = page.waitForResponse((response) => response.request().method() === "POST"
          && new URL(response.url()).pathname === `/api/projects/${receipt.project}/tasks`);
        await page.getByRole("button", { name: "归档", exact: true }).click();
        expect((await archived).ok()).toBe(true);
        await page.goto(`/?v=map&kind=tasks&task_view=board&project=${encodeURIComponent(receipt.project)}`);
        await expect(page.getByRole("heading", { name: "任务看板" })).toBeVisible();
        await expect(page.getByText(receipt.title, { exact: true })).toHaveCount(0);
      }
    });
  } finally {
    await attachJourneyEvidence(testInfo, "J12", mode, timeline, transport);
  }
});
