import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J04 Founder 配置一个可执行的自动化项目入口", journey({
  id: "J04", area: "automation", risk: "critical", cases: ["C030", "C031", "C032", "C033"],
}), async ({ page }, testInfo) => {
  test.setTimeout(1_200_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  let discoveredMachineRef = "";
  let discoveredProject = "";
  observeTransport(page, transport);

  const confirm = async () => {
    const dialog = page.getByRole("alertdialog", { name: "确认运行操作" });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "确认执行" }).click();
  };

  try {
    await test.step("C030 Founder 先从机器与项目入口发现归属，再创建默认停用的自动执行位", async () => {
      const machineRow = page.getByRole("row").filter({ hasText: "core-host" }).first();
      for (let attempt = 1; attempt <= 3; attempt += 1) {
        await enter(page, "/?v=onboarding", "机器与 Agent");
        if (await machineRow.waitFor({ state: "visible", timeout: 150_000 }).then(() => true).catch(() => false)) break;
      }
      await expect(machineRow).toBeVisible({ timeout: 150_000 });
      await expect(machineRow).toHaveAttribute("data-online", "true");
      discoveredMachineRef = `machine://${(await machineRow.locator("[role=cell]").first().locator("small").textContent())?.trim() ?? ""}`;
      expect(discoveredMachineRef).toBe("machine://core-host");

      await enter(page, "/?v=map&kind=projects", "项目");
      await page.getByRole("searchbox", { name: "查找项目" }).fill("system-e2e");
      const projectLink = page.locator('[data-project-row="system-e2e"]');
      await expect(projectLink).toBeVisible();
      await projectLink.click();
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      discoveredProject = new URL(page.url()).searchParams.get("obj")?.replace(/^project:/, "") ?? "";
      expect(discoveredProject).toBe("system-e2e");

      await enter(page, "/?v=workbench&runtime_view=resources", "运行配置");
      await expect(page.getByText("Agent 运行服务：available")).toHaveCount(0);
      const create = page.locator("details").filter({ hasText: "新建自动执行位" });
      await create.getByText("＋ 新建自动执行位（高级）").click();
      await create.getByLabel("执行位 ID").fill("system-e2e-pi");
      await create.getByLabel("显示名称").fill("System E2E Pi");
      await create.getByLabel("机器引用").fill(discoveredMachineRef);
      await create.getByLabel("Agent 引用").fill("agent://system-e2e-pi");
      await create.getByLabel("兼容执行模板（高级）").fill("pi");

      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/runtime/runners");
      await create.getByRole("button", { name: "预览写入" }).click();
      await expect(page.getByRole("alertdialog", { name: "确认运行操作" })).toContainText("创建自动执行位 system-e2e-pi");
      await confirm();
      const response = await created;
      expect(response.status()).toBe(201);
      const payload = await response.json() as { runner?: { runner_ref?: string; status?: string; revision?: number } };
      expect(payload.runner).toMatchObject({ runner_ref: "system-e2e-pi", status: "disabled", revision: 1 });
      await expect(page.locator(".oc-m9-receipt")).toContainText("操作完成");
      const runnerRow = page.getByRole("row").filter({ has: page.getByRole("cell", { name: "自动执行位", exact: true }) });
      await expect(runnerRow.getByRole("button", { name: /System E2E Pi.*system-e2e-pi/ })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C030", step: "runner-created-disabled", visible: "新自动执行位先以 disabled 状态出现，并显示 Machine → Hand → Agent 承载关系",
        authority: { runner_ref: "system-e2e-pi", machine_ref: discoveredMachineRef, project: discoveredProject, hand: "pi", agent_ref: "agent://system-e2e-pi", status: "disabled", revision: 1 },
        founder_review: "高级配置是否清楚表达执行位、机器、Agent 和模板的关系，以及默认停用的安全边界",
      });
    });

    await test.step("C030 通过实时 Agent/Host 能力校验后启用执行位", async () => {
      const runnerRow = page.getByRole("row").filter({ has: page.getByRole("cell", { name: "自动执行位", exact: true }) });
      await runnerRow.getByRole("button", { name: /System E2E Pi.*system-e2e-pi/ }).click();
      await expect(page.getByRole("heading", { name: "System E2E Pi" })).toBeVisible();
      const updated = page.waitForResponse((response) => response.request().method() === "PATCH"
        && new URL(response.url()).pathname === "/api/runtime/runners/system-e2e-pi");
      await page.getByRole("button", { name: "启用", exact: true }).click();
      await expect(page.getByRole("alertdialog", { name: "确认运行操作" })).toContainText("system-e2e-pi → enabled");
      await confirm();
      const response = await updated;
      expect(response.status()).toBe(200);
      const payload = await response.json() as { runner?: { status?: string; revision?: number } };
      expect(payload.runner).toMatchObject({ status: "enabled", revision: 2 });
      await expect(page.getByText("enabled · ready", { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C030", step: "runner-enabled-after-live-validation", visible: "执行位详情在确认后变为 enabled · ready",
        authority: { provider: "omnigent", agent: "system-e2e-pi", host: "system-e2e-host", harness: "pi", runner_revision: 2 },
        founder_review: "页面是否让人理解这是经过实时 Agent 与 Host 能力匹配后的可用状态，而不只是保存了一份表单",
      });
    });

    await test.step("C030 核实 Agent 固定的 Workspace 并选择默认 Agent", async () => {
      await page.getByRole("button", { name: "system-e2e project:system-e2e", exact: true }).click();
      await expect(page.getByRole("heading", { name: "system-e2e" })).toBeVisible();
      const actions = page.locator("section.oc-m9-resource-actions").filter({ hasText: "项目自动执行" });
      await expect(actions).toContainText("固定目录：");
      await expect(actions).toContainText("/workspaces/system-e2e");
      await expect(actions.getByLabel("工作目录")).toHaveCount(0);

      await expect(actions.getByLabel("默认 Agent").locator('option[value="system-e2e-pi"]')).toHaveCount(1);
      await actions.getByLabel("默认 Agent").selectOption("system-e2e-pi");
      const defaulted = page.waitForResponse((response) => response.request().method() === "PUT"
        && new URL(response.url()).pathname === "/api/projects/system-e2e/automation");
      await actions.getByRole("button", { name: "预览设置默认 Agent" }).click();
      await expect(page.getByRole("alertdialog", { name: "确认运行操作" })).toContainText("设置 system-e2e 默认 Agent");
      await confirm();
      const defaultedResponse = await defaulted;
      expect(defaultedResponse.status()).toBe(200);
      const defaultedPayload = await defaultedResponse.json() as { policy?: { enabled?: boolean; default_runner_ref?: string; revision?: number } };
      expect(defaultedPayload.policy).toMatchObject({ enabled: false, default_runner_ref: "system-e2e-pi", revision: 1 });
      await checkpoint(page, testInfo, timeline, {
        case_id: "C030", step: "fixed-workspace-and-default-agent", visible: "Agent 创建时固定的 Workspace 只读可见，默认 Agent 已设置，开启自动执行仍需单独动作",
        authority: { project: "system-e2e", workspace: "/workspaces/system-e2e", verification: "confirmed", default_runner_ref: "system-e2e-pi", enabled: false },
        founder_review: "固定 Workspace、默认 Agent 和最后开启边界是否容易判断，且 Cockpit 是否没有重复选目录",
      });
    });

    await test.step("C030 独立确认开启策略，并在整页刷新后恢复", async () => {
      const actions = page.locator("section.oc-m9-resource-actions").filter({ hasText: "项目自动执行" });
      await expect(actions.getByRole("button", { name: "开启自动化" })).toBeEnabled();
      const enabled = page.waitForResponse((response) => response.request().method() === "PUT"
        && new URL(response.url()).pathname === "/api/projects/system-e2e/automation");
      await actions.getByRole("button", { name: "开启自动化" }).click();
      await expect(page.getByRole("alertdialog", { name: "确认运行操作" })).toContainText("开启 system-e2e 自动化");
      await confirm();
      const response = await enabled;
      expect(response.status()).toBe(200);
      const payload = await response.json() as { policy?: { enabled?: boolean; default_runner_ref?: string; revision?: number } };
      expect(payload.policy).toMatchObject({ enabled: true, default_runner_ref: "system-e2e-pi", revision: 2 });
      await expect(page.getByText("automation enabled", { exact: true })).toBeVisible();

      await page.reload();
      await expect(page.getByRole("heading", { name: "system-e2e" })).toBeVisible();
      await expect(page.getByText("automation enabled", { exact: true })).toBeVisible();
      await expect(actions).toContainText("/workspaces/system-e2e");
      await expect(actions.getByLabel("默认 Agent")).toHaveValue("system-e2e-pi");
      await expect(actions.getByRole("button", { name: "停用自动化" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C030", step: "automation-policy-persisted", visible: "刷新后项目仍显示 automation enabled、已确认 Workspace、默认执行位与停用入口",
        authority: { project: "system-e2e", policy_revision: 2, enabled: true, default_runner_ref: "system-e2e-pi", workspace_verification: "confirmed" },
        founder_review: "刷新恢复后是否能立即确认项目会在哪里、由哪个 Agent 自动执行，并能找到停止入口",
      });
    });

    let automaticTaskId = "";
    let taskUrl = "";
    await test.step("C031 从项目页面创建 automatic Task，并由 Prefect 形成唯一 Attempt 与 Session", async () => {
      await enter(page, "/?v=map&kind=projects&obj=project%3Asystem-e2e&ptab=work", "系统端到端验证");
      await page.getByRole("button", { name: "＋ 新建任务" }).click();
      await page.getByLabel("标题").fill("系统 E2E：Prefect 自动执行闭环");
      await page.getByLabel("任务目标").fill("验证 Cockpit Next 创建的 automatic Task 被唯一 Worker 消费并绑定真实 Session。");
      await page.getByLabel("推进方式").selectOption("automatic");
      await page.getByLabel(/完成标准/).fill("只创建一个 Attempt\n只绑定一个 automatic Session\n人工接管与归还使用 CAS");
      await page.getByLabel(/执行补充/).fill("保持运行，等待 Founder 验证控制权切换。");
      await expect(page.getByText("创建后由这个项目的默认机器与 Agent 自动执行。", { exact: true })).toBeVisible();
      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/projects/system-e2e/tasks");
      await page.getByRole("button", { name: "创建 Task" }).click();
      const response = await created;
      expect(response.status()).toBe(201);
      const payload = await response.json() as { task?: { id?: string; execution?: { mode?: string; materials_committed?: boolean } } };
      automaticTaskId = String(payload.task?.id ?? "");
      expect(automaticTaskId).toMatch(/^\d+$/);
      expect(payload.task?.execution).toMatchObject({ mode: "automatic", materials_committed: true });

      taskUrl = `/?v=map&kind=projects&obj=project%3Asystem-e2e&ptab=work&task=${automaticTaskId}`;
      await enter(page, taskUrl, "系统 E2E：Prefect 自动执行闭环");
      await page.getByRole("button", { name: /进入执行 DAG/ }).click();
      await expect(page.getByText(`执行 TASK #${automaticTaskId}`, { exact: false })).toBeVisible({ timeout: 30_000 });
      await expect.poll(async () => {
        const stats = await page.locator(".oc-m5-execution-stats span").allTextContents();
        const count = (label: string) => Number(stats.find((value) => value.includes(label))?.match(/\d+/)?.[0] ?? -1);
        return { attempts: count("Attempts"), sessions: count("Sessions") };
      }, { timeout: 240_000, intervals: [1_000, 2_000, 3_000, 5_000] }).toEqual({ attempts: 1, sessions: 1 });
      await expect(page.getByText("由自动化管理 · Task 协作已生效", { exact: true })).toBeVisible();
      await expect(page.getByRole("button", { name: "人工接管" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C031", step: "automatic-task-dag-entered", visible: "automatic Root Task 的 DAG 详情显示就绪状态、OC 自动执行、材料已发布和协作上下文已建立",
        authority: { project: "system-e2e", task_id: automaticTaskId, execution_mode: "automatic", materials_committed: true },
        founder_review: "进入 DAG 后，业务 Task 身份、自动推进方式和可派发材料状态是否先于运行技术细节被理解",
      });
      const executionPanel = page.locator(".oc-m5-execution");
      await executionPanel.scrollIntoViewIfNeeded();
      await expect(executionPanel.locator(".oc-m5-execution-stats")).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C031", step: "prefect-attempt-and-session-bound", visible: "automatic Task 进入运行中，并只显示 1 个 Prefect Attempt 与 1 个由自动化管理的 Session",
        authority: { project: "system-e2e", task_id: automaticTaskId, attempts: 1, sessions: 1, origin: "automation", collaboration: "active" },
        founder_review: "从 Task 详情能否清楚理解 Prefect Attempt、Agent Session 与当前业务任务的关系",
      });
    });

    await test.step("C032 Founder 用 CAS 接管并归还同一 Attempt", async () => {
      const taken = page.waitForResponse((response) => response.request().method() === "POST"
        && /\/api\/attempts\/pat_[a-f0-9]{32}\/takeover$/.test(new URL(response.url()).pathname));
      const refreshedExecution = page.waitForResponse(async (response) => {
        if (response.request().method() !== "GET"
          || new URL(response.url()).pathname !== `/api/projects/system-e2e/tasks/${automaticTaskId}/execution`
          || response.status() !== 200) return false;
        const payload = await response.json().catch(() => null) as {
          attempts?: { control_mode?: string; control_revision?: number }[];
        } | null;
        return payload?.attempts?.some((attempt) => attempt.control_mode === "human_control"
          && attempt.control_revision === 3) === true;
      }, { timeout: 90_000 });
      const refreshedContext = page.waitForResponse((response) => response.request().method() === "GET"
        && new URL(response.url()).pathname === `/api/projects/system-e2e/tasks/${automaticTaskId}/context`
        && response.status() === 200, { timeout: 90_000 });
      await page.getByRole("button", { name: "人工接管" }).click();
      const takenResponse = await taken;
      expect(takenResponse.status()).toBe(200);
      const takenPayload = await takenResponse.json() as { attempt?: { attempt_id?: string; control_mode?: string; control_revision?: number } };
      expect(takenPayload.attempt).toMatchObject({ control_mode: "human_control", control_revision: 3 });
      await expect(page.getByRole("button", { name: "归还自动控制" })).toBeVisible({ timeout: 30_000 });
      await Promise.all([refreshedExecution, refreshedContext]);

      // The account facade can briefly report an unavailable session while
      // the full stack is reconciling the control write. Re-enter through the
      // same visible recovery path used by every other cross-service journey.
      await enter(page, page.url(), "系统 E2E：Prefect 自动执行闭环");
      await expect(page.getByRole("button", { name: "归还自动控制" })).toBeVisible({ timeout: 90_000 });
      await expect(page.locator(".oc-m5-execution-stats span").filter({ hasText: "Attempts" })).toContainText("1");
      await expect(page.locator(".oc-m5-execution-stats span").filter({ hasText: "Sessions" })).toContainText("1");

      const returned = page.waitForResponse((response) => response.request().method() === "POST"
        && /\/api\/attempts\/pat_[a-f0-9]{32}\/return$/.test(new URL(response.url()).pathname));
      await page.getByRole("button", { name: "归还自动控制" }).click();
      const returnedResponse = await returned;
      expect(returnedResponse.status()).toBe(200);
      const returnedPayload = await returnedResponse.json() as { attempt?: { attempt_id?: string; control_mode?: string; control_revision?: number } };
      expect(returnedPayload.attempt).toMatchObject({ attempt_id: takenPayload.attempt?.attempt_id, control_mode: "automation_control", control_revision: 5 });
      const executionPanel = page.locator(".oc-m5-execution");
      await executionPanel.scrollIntoViewIfNeeded();
      await expect(executionPanel.locator(".oc-m5-execution-stats")).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C032", step: "attempt-taken-and-returned", visible: "接管后的人工控制在刷新后保持；归还时仍是同一 Attempt 与同一 Session",
        authority: { attempt_id: returnedPayload.attempt?.attempt_id, control_mode: "automation_control", control_revision: 5, attempts: 1, sessions: 1 },
        founder_review: "人工控制能否跨刷新恢复，归还是否作用于同一 Attempt，并避免把 Agent 合法完成后的终态误判为状态丢失",
      });
    });

    await test.step("C033 Agent 经 OC MCP 发布证据，Prefect 自动完成 Root Task", async () => {
      await page.getByText(`执行 TASK #${automaticTaskId}`, { exact: false }).waitFor({ state: "visible", timeout: 30_000 });
      await expect.poll(async () => {
        return (await page.locator(".oc-m5-task-detail dl").first().locator("dd").first().textContent())?.trim() === "完成";
      }, { timeout: 300_000, intervals: [3_000, 5_000, 10_000] }).toBe(true);

      await expect(page.getByText("自动执行 · 已完成", { exact: true })).toBeVisible({ timeout: 30_000 });
      await expect(page.getByRole("button", { name: "人工接管" })).toHaveCount(0);
      const findings = page.locator(".oc-m5-task-context details").filter({
        has: page.locator("summary strong").filter({ hasText: /^执行发现$/ }),
      });
      await findings.locator("summary").click();
      await expect(findings).toContainText("Prefect dispatched one Attempt");
      const acceptance = page.locator(".oc-m5-task-context details").filter({
        has: page.locator("summary strong").filter({ hasText: /^验收证据$/ }),
      });
      await expect(acceptance).toContainText("OC-ACCEPTANCE: PASS");
      await findings.scrollIntoViewIfNeeded();
      await expect(findings).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C033", step: "agent-evidence-published", visible: "完成后的 Task Context 展示 Agent 发布的执行发现，并标明验收证据已有内容",
        authority: { project: "system-e2e", task_id: automaticTaskId, attempt_outcome: "succeeded", findings: true, acceptance_passed: true },
        founder_review: "执行发现、逐项验收与自动完成之间的证据顺序是否足以支持交付判断",
      });
      const acceptanceBody = acceptance.locator("pre");
      await acceptanceBody.scrollIntoViewIfNeeded();
      await expect(acceptanceBody).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C033", step: "agent-acceptance-passed", visible: "验收证据正文直接显示 OC-ACCEPTANCE: PASS 与逐项通过结果",
        authority: { project: "system-e2e", task_id: automaticTaskId, acceptance_passed: true },
        founder_review: "PASS 是否由逐项证据支持，而不是只显示一个无来源的完成徽标",
      });

      await enter(page, taskUrl, "系统 E2E：Prefect 自动执行闭环");
      const done = page.locator(".oc-m5-board > section").filter({
        has: page.locator("header > strong").filter({ hasText: /^完成$/ }),
      });
      const doneCard = done.getByRole("button", { name: /系统 E2E：Prefect 自动执行闭环/ });
      await expect(doneCard).toBeVisible();
      await doneCard.scrollIntoViewIfNeeded();
      await expect(doneCard).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C033", step: "agent-evidence-completed-root", visible: "同一 Root Task 经 Prefect 推进到完成列；完成卡片与右侧完整任务状态同时进入视口",
        authority: { project: "system-e2e", task_id: automaticTaskId, task_status: "done", attempt_outcome: "succeeded", findings: true, acceptance_passed: true },
        founder_review: "自动完成后，已完成状态、执行发现与逐项验收证据是否足以让 Founder 判断结果可信",
      });
    });

    expect(transport.filter((item) => item.method === "POST" && item.path === "/api/runtime/runners" && item.status === 201)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "PATCH" && item.path === "/api/runtime/runners/system-e2e-pi" && item.status === 200)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "PUT" && item.path === "/api/projects/system-e2e/workspace")).toHaveLength(0);
    expect(transport.filter((item) => item.method === "PUT" && item.path === "/api/projects/system-e2e/automation" && item.status === 200)).toHaveLength(2);
    expect(transport.filter((item) => item.method === "POST" && item.path === "/api/projects/system-e2e/tasks" && item.status === 201)).toHaveLength(1);
    // One discovery read is legitimate before the automatic Session binding
    // becomes visible. Once bound, the detail must not keep polling manual
    // Session candidates and competing with execution/context reads.
    expect(transport.filter((item) => item.method === "GET" && item.status === 200
      && item.path === `/api/projects/system-e2e/tasks/${automaticTaskId}/session-candidates`).length).toBeLessThanOrEqual(1);
    expect(transport.filter((item) => item.method === "POST" && /\/api\/attempts\/pat_[a-f0-9]{32}\/takeover$/.test(item.path) && item.status === 200)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "POST" && /\/api\/attempts\/pat_[a-f0-9]{32}\/return$/.test(item.path) && item.status === 200)).toHaveLength(1);
  } finally {
    await attachJourneyEvidence(testInfo, "J04", mode, timeline, transport);
  }
});
