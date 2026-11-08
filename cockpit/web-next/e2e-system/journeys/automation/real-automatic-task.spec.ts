import { expect, test, type Page, type TestInfo } from "@playwright/test";
import type { RuntimeCenterPage } from "@oc/contract/runtime-center";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";
import { archiveRuntimeSessions, cleanupRealAutomaticArtifacts, requiredRealEnv } from "../../support/real-runtime";
import { enterTaskDag } from "../../support/task-dag";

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

interface TaskDocument {
  readonly id?: string;
  readonly title?: string;
  readonly status?: string;
  readonly execution?: { readonly mode?: string };
}

async function boundedGet(page: Page, path: string) {
  try {
    return await page.request.get(path, { timeout: 30_000 });
  } catch {
    return undefined;
  }
}

async function reconcileCreatedTask(page: Page, project: string, title: string): Promise<TaskDocument> {
  let created: TaskDocument | undefined;
  await expect.poll(async () => {
    const response = await boundedGet(page, `/v1/work/tasks?project=${encodeURIComponent(project)}&limit=100`);
    if (!response?.ok()) return "";
    const body = await response.json() as { tasks?: TaskDocument[] };
    const matches = (body.tasks ?? []).filter((item) => item.title === title);
    expect(matches.length, `ambiguous create must reconcile to exactly one Task named ${title}`).toBeLessThanOrEqual(1);
    created = matches[0];
    return String(created?.id ?? "");
  }, {
    timeout: 120_000,
    intervals: [2_000, 5_000, 10_000],
    message: "创建响应丢失时，只读取 authority 确认唯一结果，绝不重放写操作",
  }).not.toBe("");
  return created!;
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
  await expect(page.getByRole("navigation", { name: "工作视图" })).toBeVisible();
  await page.getByRole("button", { name: "＋ 新建任务" }).click();
  await page.getByLabel("标题").fill(title);
  await page.getByLabel("任务目标").fill([
    "这是 One Creator Full E2E 的真实自动任务。不要修改项目文件。",
    `读取当前 Task Context，并通过 OC MCP 发布执行发现，发现中必须包含 ${marker}。不要只在对话中回复，必须写入 Task Result。`,
  ].join("\n"));
  await page.getByLabel("推进方式").selectOption("automatic");
  await page.getByLabel(/完成标准/).fill([
    `执行发现包含 ${marker}`,
    "只形成一个 Attempt 和一个 automatic Session",
    "逐条发布验收结果，最终包含精确行 OC-ACCEPTANCE: PASS",
  ].join("\n"));
  await page.getByLabel(/执行补充/).fill([
    "必须在本轮完成以下顺序，不要只描述计划：",
    "1. 使用 oc-app MCP 的 contexture_discover/read 找到 work/root-task-execution/root-task-result/task-result；",
    `2. 调用 task-result 的写入能力发布 findings.md，并写入精确标记 ${marker}；`,
    "3. 逐条发布 acceptance.md，末行必须是 OC-ACCEPTANCE: PASS；",
    "4. 只使用当前自动 Session，完成后停止；不修改项目文件，不操作 Git。",
  ].join("\n"));
  await expect(page.getByText("创建后由这个项目的默认机器与 Agent 自动执行。", { exact: true })).toBeVisible();
  const created = page.waitForResponse((response) => response.request().method() === "POST"
    && new URL(response.url()).pathname === "/v1/work/tasks", { timeout: 60_000 });
  await page.getByRole("button", { name: "创建 Task" }).click();
  const createResponse = await created.catch(() => undefined);
  let task: TaskDocument | undefined;
  if (createResponse) {
    expect(createResponse.status()).toBe(201);
    const payload = await createResponse.json() as { task?: TaskDocument };
    task = payload.task;
  } else {
    task = await reconcileCreatedTask(page, target.project, title);
  }
  const taskId = String(task?.id ?? "");
  expect(taskId).not.toBe("");
  expect(task?.execution?.mode).toBe("automatic");

  const dagParams = new URLSearchParams({
    v: "map", kind: "projects", obj: `project:${target.project}`, ptab: "work", work_view: "dag",
    task: taskId, sel: taskId,
  });
  const dagHref = `/?${dagParams.toString()}`;
  const taskReady = page.getByText(`执行 TASK #${taskId}`, { exact: false });
  await enterTaskDag(page, dagHref, taskReady);

  let center: RuntimeCenterPage | undefined;
  let converged = false;
  const deadline = Date.now() + 600_000;
  while (Date.now() < deadline) {
    const taskResponse = await boundedGet(page, `/v1/work/task?project=${encodeURIComponent(target.project)}&task_id=${taskId}`);
    const status = taskResponse?.ok() ? String((await taskResponse.json() as TaskDocument).status ?? "") : "";
    const runtime = await boundedGet(page, "/v1/runtime-center?session_limit=100");
    if (runtime?.ok()) center = await runtime.json() as RuntimeCenterPage;
    const attempts = center?.attempts.filter((item) => item.project === target.project && item.task_id === taskId) ?? [];
    if (status === "blocked") {
      throw new Error(`automatic Task ${target.project}#${taskId} blocked: ${attempts.at(-1)?.outcome_reason ?? "unknown reason"}`);
    }
    const session = center?.sessions.find((item) => item.context.project === target.project && item.context.task_id === taskId);
    if (status === "done" && session?.binding?.origin === "automation" && session.machine_ref === target.machineRef
        && session.attempt?.runner_ref === target.runnerRef && session.attempt?.outcome === "succeeded" && attempts.length === 1) {
      converged = true;
      break;
    }
    await page.waitForTimeout(3_000);
  }
  expect(converged, `automatic Task ${target.project}#${taskId} did not converge before timeout`).toBe(true);
  const completedSession = center!.sessions.find((item) => item.context.project === target.project && item.context.task_id === taskId);
  const completedAttempts = center!.attempts.filter((item) => item.project === target.project && item.task_id === taskId);
  expect(completedSession?.attempt?.outcome).toBe("succeeded");
  expect(completedAttempts).toHaveLength(1);

  await enterTaskDag(page, dagHref, taskReady);
  await expect(page.getByText("自动执行 · 已完成", { exact: true })).toBeVisible({ timeout: 120_000 });
  await expect(page.locator(".oc-m5-execution-stats span").filter({ hasText: "Attempts" })).toContainText("1");
  await expect(page.locator(".oc-m5-execution-stats span").filter({ hasText: "Sessions" })).toContainText("1");
  const findings = page.locator(".oc-m5-task-context details").filter({ has: page.locator("summary", { hasText: /^执行发现/ }) });
  await findings.locator("summary").click();
  await expect(findings).toContainText(marker);
  const acceptance = page.locator(".oc-m5-task-context details").filter({ has: page.locator("summary", { hasText: /^验收证据/ }) });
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
  id: "J12", area: "automation", risk: "critical", cases: ["C109", "C110", "C111", "C112", "C113"],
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
    await test.step("C109 在真实花费前清理上次中断的 Full E2E 数据", async () => {
      // Install the authenticated Founder session before using the same
      // browser request context for the preflight authority reads.
      await enter(page, "/?v=workbench", "全部现场");
      const cleanup = await cleanupRealAutomaticArtifacts(page, targets.map(({ project }) => project));
      await checkpoint(page, testInfo, timeline, {
        case_id: "C109", step: "real-e2e-preflight-cleanup",
        visible: "只清理本套 Full E2E 前缀的遗留 Task/Session，清理失败不会进入真实模型步骤",
        authority: { projects: targets.map(({ project }) => project), ...cleanup },
        founder_review: "真实花费开始前，是否确认没有上次中断留下的测试执行数据",
      });
    });

    await test.step("C110 两个项目的自动化路由必须预先精确绑定到两台 Pi 机器", async () => {
      await enter(page, "/?v=workbench&runtime_view=resources", "运行配置");
      let center: RuntimeCenterPage | undefined;
      await expect.poll(async () => {
        const response = await boundedGet(page, "/v1/runtime-center?session_limit=100");
        if (!response?.ok()) return false;
        center = await response.json() as RuntimeCenterPage;
        return true;
      }, {
        timeout: 60_000,
        intervals: [1_000, 2_000, 5_000],
        message: "真实花费前的只读路由预检应从候选边缘瞬时失败中恢复",
      }).toBe(true);
      for (const target of targets) {
        const policy = center!.projects.find((item) => item.project === target.project);
        const runner = center!.runners.find((item) => item.runner_ref === target.runnerRef);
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

    await test.step("通过项目页面归档 Task，并从运行中心结束对应现场", async () => {
      for (const receipt of receipts) {
        await enter(page, `/?v=map&kind=projects&obj=${encodeURIComponent(`project:${receipt.project}`)}&ptab=work`, /.+/);
        await expect(page.getByRole("navigation", { name: "工作视图" })).toBeVisible();
        await page.getByRole("button").filter({ hasText: receipt.title }).first().click();
        await expect(page.getByRole("heading", { name: receipt.title })).toBeVisible({ timeout: 30_000 });
        await page.getByRole("button", { name: /进入执行 DAG/ }).click();
        await expect(page.getByRole("region", { name: "项目工作 · 执行 DAG" })).toBeVisible({ timeout: 30_000 });
        const archived = page.waitForResponse((response) => response.request().method() === "POST"
          && new URL(response.url()).pathname === "/v1/work/tasks/archive", { timeout: 60_000 });
        await page.getByRole("button", { name: "归档", exact: true }).click();
        const archiveResponse = await archived.catch(() => undefined);
        if (archiveResponse) expect(archiveResponse.ok()).toBe(true);
        else {
          await expect.poll(async () => {
            const response = await boundedGet(page, `/v1/work/task?project=${encodeURIComponent(receipt.project)}&task_id=${receipt.taskId}`);
            return Boolean(response?.ok()) && (await response!.json() as TaskDocument).status === "archived";
          }, {
            timeout: 120_000,
            intervals: [2_000, 5_000, 10_000],
            message: "归档响应丢失时，只读取 authority 确认结果，绝不重放归档",
          }).toBe(true);
        }
        await enter(page, `/?v=map&kind=projects&obj=${encodeURIComponent(`project:${receipt.project}`)}&ptab=work`, /.+/);
        await expect(page.getByRole("navigation", { name: "工作视图" })).toBeVisible();
        await expect(page.getByText(receipt.title, { exact: true })).toHaveCount(0);
      }
      await enter(page, "/?v=workbench", "全部现场");
      await archiveRuntimeSessions(page, receipts.map((receipt) => receipt.sessionRef));
    });
  } finally {
    await attachJourneyEvidence(testInfo, "J12", mode, timeline, transport);
  }
});
