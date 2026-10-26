import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J07 Founder 从 Team 能力发现走到治理、演化与学习闭环", journey({
  id: "J07", area: "team", risk: "high", cases: ["C060", "C061", "C062", "C063", "C064"],
}), async ({ page }, testInfo) => {
  test.setTimeout(900_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const title = "系统 E2E：补充发布审计职责";
  observeTransport(page, transport);

  try {
    await test.step("C064 从 Team Role 目录发现并打开真实 Tool 合同", async () => {
      await enter(page, "/?v=map&kind=team", "团队能力系统");
      await expect(page.getByRole("tree", { name: "Team Role 目录" })).toBeVisible();
      await page.getByRole("searchbox", { name: "搜索 Role 或成员能力" }).fill("look-up-library-docs");
      const architect = page.getByRole("treeitem", { name: /architect/i });
      await expect(architect).toBeVisible({ timeout: 10_000 });
      await architect.click();
      await expect(page.getByRole("heading", { name: "architect", exact: true })).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C064", step: "team-role-located", visible: "Role 目录经过搜索只保留相关 Team/Role；选择 architect 后展示同一路径下的职责详情",
        authority: { role: "architect", topology: "Team → Role" }, founder_review: "搜索、目录职责定位和 Role 详情身份是否构成清楚的发现路径",
      });
      await page.getByRole("navigation", { name: /architect Role 分区/ }).getByRole("link", { name: /Tools/ }).click();
      const tool = page.getByRole("button", { name: /look-up-library-docs/ });
      await expect(tool).toBeVisible();
      await tool.scrollIntoViewIfNeeded();
      await expect(tool).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C064", step: "team-role-capability-located", visible: "architect 详情列出所属 Skill 与 Tool；目标 Tool 完整进入视口并标明调用边界",
        authority: { role: "architect", capability: "tool:look-up-library-docs", topology: "Team → Role → capability member" }, founder_review: "搜索、目录职责定位和能力成员是否共同构成清楚的发现路径",
      });
      await tool.click();
      await expect(page).toHaveURL(/team_view=tools&team_item=tool%3Alook-up-library-docs/);
      await expect(page.getByRole("heading", { level: 3, name: "look-up-library-docs" })).toBeVisible();
      await expect(page.getByRole("heading", { name: "调用参数" })).toBeVisible();
      await expect(page.getByText("library_id", { exact: true })).toBeVisible();
      await enter(page, page.url(), "look-up-library-docs");
      await expect(page.getByRole("heading", { level: 3, name: "look-up-library-docs" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C064", step: "team-capability-discovered", visible: "从 Team Role 目录搜索到 architect 的 look-up-library-docs，并打开可恢复的真实 Tool 参数合同",
        authority: { role: "architect", capability: "tool:look-up-library-docs", source: "compiled Team declarations" }, founder_review: "Role、Skill、Tool 的层级是否自然，能否从职责快速找到可调用能力及其边界",
      });
    });

    await test.step("C060 先审阅影响范围，再显式确认批准", async () => {
      await page.goto("/?v=map&kind=team&team_area=governance");
      await expect(page.getByRole("heading", { name: "从推荐判断到声明治理" })).toBeVisible();
      const card = page.locator("article.oc-m8-review-card").filter({ hasText: title });
      await expect(card).toContainText("role_candidate");
      await expect(card).toContainText("批准后只允许进入 PR / apply");
      await expect(card).toContainText("system-e2e");
      await card.getByRole("button", { name: "批准晋级" }).click();

      const dialog = page.getByRole("alertdialog", { name: "确认团队治理动作" });
      await expect(dialog).toContainText(`确认 批准 · ${title}`);
      await expect(dialog).toContainText("不会在浏览器里直接修改 Team 声明");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C060", step: "explicit-confirmation", visible: "批准前展示二次确认以及 PR/apply 权限边界",
        authority: { draft_id: "trd_system_e2e_review", state: "pending" }, founder_review: "影响说明与二次确认是否足以支持一次严肃治理判断",
      });

      const decided = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/team/drafts/trd_system_e2e_review/decision");
      await dialog.getByRole("button", { name: "确认写入" }).click();
      const response = await decided;
      expect(response.status()).toBe(200);
      const payload = await response.json() as {
        result?: { ok?: boolean; result?: { applies_to?: string; next_step?: string } };
      };
      expect(payload.result?.ok).toBe(true);
      expect(payload.result?.result?.applies_to).toBe("oc_app/capabilities/team/profiles/");
      expect(payload.result?.result?.next_step).toContain("open a pull request");

      const approvalReceipt = page.getByRole("status").filter({ hasText: "批准已记录" });
      await expect(approvalReceipt).toContainText("trd_system_e2e_review");
      await expect(approvalReceipt).toContainText("尚未应用 Team 声明");
      await expect(approvalReceipt).toContainText("提交 PR / apply");
      await expect(card).toHaveCount(0);
      await approvalReceipt.scrollIntoViewIfNeeded();
      await expect(approvalReceipt).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C060", step: "approved-with-receipt", visible: "待审卡片消失；Authority 回执明确写出已批准、尚未应用以及下一步 PR/apply",
        authority: { status: "approved", applies_to: "oc_app/capabilities/team/profiles/", declaration_applied: false }, founder_review: "批准结果是否清楚表达下一步仍是 PR/apply，而不是已经上线",
      });
    });

    await test.step("C060 刷新后保持已裁决，不能重复批准", async () => {
      await enter(page, page.url(), "从推荐判断到声明治理");
      await expect(page.getByRole("heading", { name: "从推荐判断到声明治理" })).toBeVisible();
      await expect(page.locator("article.oc-m8-review-card").filter({ hasText: title })).toHaveCount(0);
      const emptyDraftQueue = page.getByText("没有待审核 Draft。", { exact: true });
      await emptyDraftQueue.scrollIntoViewIfNeeded();
      await expect(emptyDraftQueue).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C060", step: "decision-persisted", visible: "整页刷新后 Draft 不再出现在待审队列",
        authority: { status: "approved", repeat_decision: "unavailable" }, founder_review: "刷新后的队列是否让已处理与待处理边界一目了然",
      });
    });

    let tasksetId = "";
    await test.step("C061 只有人工确认过的任务集才能进入证据账本", async () => {
      await page.getByRole("link", { name: "能力建设", exact: true }).click();
      await expect(page.getByRole("heading", { name: "告诉团队，你希望它接下来会什么" })).toBeVisible();
      await page.getByText("已有能力优化 · SkillOpt", { exact: true }).click();
      const build = page.locator("details").filter({ hasText: "能力构建流水线" });
      await build.getByLabel("归属 Skill").selectOption("research");
      await build.getByLabel("任务集 JSON").setInputFiles({
        name: "research-system-e2e.json",
        mimeType: "application/json",
        buffer: Buffer.from(JSON.stringify([
          {
            id: "system-e2e-units-train", intent: "回答长度时必须包含 SI 单位", split: "train",
            reference_kind: "exact", reference: "5 m", tags: ["rule:units-si"],
          },
          {
            id: "system-e2e-units-validation", intent: "回答距离时必须包含 SI 单位", split: "val",
            reference_kind: "exact", reference: "8 m", tags: ["rule:units-si"],
          },
        ])),
      });
      await expect(build.getByText("已读取 2 条任务" )).toBeVisible();
      const save = build.getByRole("button", { name: "保存任务集 · 2" });
      await expect(save).toBeDisabled();
      await build.getByRole("checkbox", { name: /我已检查任务内容与敏感信息/ }).check();

      const recorded = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/team/ops/tasksets");
      await save.click();
      const response = await recorded;
      expect(response.status()).toBe(200);
      const payload = await response.json() as { taskset?: { taskset_id?: string; reviewed?: boolean; task_count?: number; reviewed_by?: string } };
      tasksetId = String(payload.taskset?.taskset_id ?? "");
      expect(tasksetId).toMatch(/^tset_/);
      expect(payload.taskset).toMatchObject({ reviewed: true, task_count: 2 });
      await expect(page.getByText(`taskset recorded · ${tasksetId}`, { exact: true })).toBeVisible();
      const tasksetLedgerRow = build.locator(".oc-m8-taskset-ledger article").filter({ hasText: tasksetId });
      await expect(tasksetLedgerRow).toContainText("2 tasks");
      await tasksetLedgerRow.scrollIntoViewIfNeeded();
      await expect(tasksetLedgerRow).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C061", step: "reviewed-evidence-recorded", visible: "人工确认后任务集进入证据账本，画面显示真实 ID、2 条任务与审阅身份",
        authority: { taskset_id: tasksetId, reviewed: true, task_count: 2, split: ["train", "val"] }, founder_review: "任务内容检查与敏感信息授权是否足够明确，证据账本是否可追溯",
      });
    });

    await test.step("C061 发起有上限的 mock 预演并留下运行记录", async () => {
      const build = page.locator("details").filter({ hasText: "能力构建流水线" });
      await build.getByLabel("目标 Skill").selectOption("research");
      await expect(build.getByLabel("已审核 Taskset").locator(`option[value="${tasksetId}"]`)).toHaveCount(1);
      await build.getByLabel("已审核 Taskset").selectOption(tasksetId);
      const rehearsed = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/team/ops/runs");
      await build.getByRole("button", { name: "先预演" }).click();
      const response = await rehearsed;
      expect(response.status()).toBe(201);
      expect(response.request().postDataJSON()).toMatchObject({
        skill: "research", taskset_id: tasksetId, backend: "mock", max_tasks: 8, edit_budget: 2, dry_run: true,
      });
      const payload = await response.json() as { run?: { run_id?: string; taskset_id?: string; backend?: string; dry_run?: boolean; adopted?: boolean } };
      const runId = String(payload.run?.run_id ?? "");
      expect(runId).toMatch(/^trun_/);
      expect(payload.run).toMatchObject({ taskset_id: tasksetId, backend: "mock", dry_run: true });
      expect(payload.run?.adopted).not.toBe(true);
      const rehearsalReceipt = page.getByText(`evolution rehearsal · ${runId}`, { exact: true });
      await expect(rehearsalReceipt).toBeVisible();
      await rehearsalReceipt.scrollIntoViewIfNeeded();
      await expect(rehearsalReceipt).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C061", step: "bounded-rehearsal", visible: "预演显示真实运行 ID，页面明确最多 8 个任务、编辑预算 2、Authority ceiling 不提升",
        authority: { run_id: runId, backend: "mock", dry_run: true, max_tasks: 8, edit_budget: 2, adopted: false }, founder_review: "预演与真实优化的区别、成本边界和不自动采用边界是否足够醒目",
      });
    });

    let candidateRunId = "";
    await test.step("C062 候选可以产生，但 Provider 无权直接采用", async () => {
      const build = page.locator("details").filter({ hasText: "能力构建流水线" });
      const evolved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/team/ops/runs");
      await build.getByRole("button", { name: "开始优化" }).click();
      const response = await evolved;
      expect(response.status()).toBe(201);
      expect(response.request().postDataJSON()).toMatchObject({
        skill: "research", taskset_id: tasksetId, backend: "mock", max_tasks: 8, edit_budget: 2, dry_run: false,
      });
      const payload = await response.json() as { run?: { run_id?: string; accepted?: boolean; has_proposal?: boolean; adopted?: boolean; gate_action?: string } };
      candidateRunId = String(payload.run?.run_id ?? "");
      expect(candidateRunId).toMatch(/^trun_/);
      expect(payload.run).toMatchObject({ accepted: true, has_proposal: true });
      expect(payload.run?.adopted).not.toBe(true);
      await expect(page.getByText(`evolution started · ${candidateRunId}`, { exact: true })).toBeVisible();
      await page.getByRole("link", { name: "治理", exact: true }).click();
      await expect(page.getByRole("heading", { name: "从推荐判断到声明治理" })).toBeVisible();
      const candidate = page.locator("article.oc-m8-review-card").filter({ hasText: candidateRunId });
      await expect(candidate).toContainText("候选待送审");
      await expect(candidate).toContainText("尚未批准 · 尚未应用");
      await candidate.scrollIntoViewIfNeeded();
      await expect(candidate).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C062", step: "candidate-staged", visible: "真实 mock 演化通过 gate 后进入机器候选区；画面显示运行 ID、候选待送审、尚未批准且尚未应用",
        authority: { run_id: candidateRunId, accepted: true, has_proposal: true, adopted: false }, founder_review: "候选与已采用能力是否在视觉和措辞上完全不会混淆",
      });
    });

    await test.step("C062 人工送审只生成待审 Draft，不绕过第二次治理判断", async () => {
      await expect(page.getByRole("heading", { name: "从推荐判断到声明治理" })).toBeVisible();
      const candidate = page.locator("article.oc-m8-review-card").filter({ hasText: candidateRunId });
      await expect(candidate).toContainText("research");
      await candidate.getByRole("button", { name: "送入审核" }).click();
      const dialog = page.getByRole("alertdialog", { name: "确认团队治理动作" });
      await expect(dialog).toContainText("尚未批准，也不会应用 Contexture 声明");

      const promoted = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/team/ops/runs/${candidateRunId}/promote`);
      await dialog.getByRole("button", { name: "确认写入" }).click();
      const response = await promoted;
      expect(response.status()).toBe(200);
      const payload = await response.json() as { ok?: boolean; draft_id?: string; draft?: { status?: string; source?: string } };
      const draftId = String(payload.draft_id ?? "");
      expect(draftId).toMatch(/^trd_/);
      expect(payload.draft).toMatchObject({ status: "pending", source: "team-construction:skillopt-sleep" });
      await expect(page.getByText(`送审 · research · ${draftId}`, { exact: true })).toBeVisible();
      await expect(candidate).toHaveCount(0);
      const pendingDraft = page.locator("article.oc-m8-review-card").filter({ hasText: draftId });
      await expect(pendingDraft).toContainText("优化 Skill：research");
      await expect(pendingDraft).toContainText("待人工批准");
      await expect(pendingDraft).toContainText("尚未应用 Team 声明");
      await expect(pendingDraft.getByRole("button", { name: "批准晋级" })).toBeVisible();
      await pendingDraft.scrollIntoViewIfNeeded();
      await expect(pendingDraft).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C062", step: "candidate-promoted-to-pending-draft", visible: "送审后候选进入人工 Draft 队列，仍需再次批准",
        authority: { run_id: candidateRunId, draft_id: draftId, draft_status: "pending", declaration_applied: false }, founder_review: "从候选到待审 Draft 的状态升级是否清晰，是否明确仍未应用",
      });
    });

    let constructionId = "";
    await test.step("C063 Session 学习推荐经人工判断才进入能力建设", async () => {
      const recommendationTitle = "系统 E2E：加强研究结论的来源核验";
      const recommendation = page.locator(".oc-learning-recommendations article").filter({ hasText: recommendationTitle });
      await expect(recommendation).toContainText("role:researcher");
      await expect(recommendation).toContainText("session://system-e2e/research-review");
      await recommendation.getByRole("button", { name: "进入能力建设" }).click();
      const decision = page.locator("form.oc-learning-decision");
      await expect(decision).toContainText(recommendationTitle);
      await decision.getByLabel("判断理由").fill("该缺口重复出现且影响研究可信度，同意建立能力建设记录。 ");

      const built = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/team/ops/learning/recommendation/decision");
      await decision.getByRole("button", { name: "确认进入能力建设" }).click();
      const response = await built;
      expect(response.status()).toBe(200);
      expect(response.request().postDataJSON()).toMatchObject({ recommendation_id: "rec_system_e2e_research", action: "build" });
      const payload = await response.json() as { recommendation?: { status?: string; construction_id?: string; decision?: { action?: string } } };
      constructionId = String(payload.recommendation?.construction_id ?? "");
      expect(constructionId).toMatch(/^ta_[a-f0-9]{24}$/);
      expect(payload.recommendation).toMatchObject({ status: "building", decision: { action: "build" } });
      await expect(page).toHaveURL(new RegExp(`team_task=${constructionId}`));
      await expect(page.getByRole("heading", { name: /多次 Session 显示研究结论/ })).toBeVisible();
      await expect(page.getByText("研究结论需要更明确的一手来源与失败关闭规则", { exact: false }).first()).toBeVisible();
      const origin = page.getByRole("region", { name: "人工判断后进入建设" });
      await expect(origin).toContainText("该缺口重复出现且影响研究可信度，同意建立能力建设记录。");
      await expect(origin).toContainText("session://system-e2e/research-review");
      await origin.scrollIntoViewIfNeeded();
      await expect(origin).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C063", step: "recommendation-became-construction", visible: "推荐经人工判断后转为 researcher 能力建设记录；画面保留判断理由与原始 Session 证据",
        authority: { recommendation_id: "rec_system_e2e_research", status: "building", construction_id: constructionId, draft_created: false }, founder_review: "从 Session 证据、判断理由到建设记录的因果链是否可信且可追溯",
      });
    });

    await test.step("C063 刷新后仍能恢复同一建设记录", async () => {
      await enter(page, page.url(), /多次 Session 显示研究结论/);
      await expect(page).toHaveURL(new RegExp(`team_task=${constructionId}`));
      await expect(page.getByRole("heading", { name: /多次 Session 显示研究结论/ })).toBeVisible();
      await expect(page.getByText("记录版本 2", { exact: true })).toBeVisible();
      await expect(page.getByText(constructionId, { exact: true })).toBeVisible();
      await expect(page.getByRole("status").filter({ hasText: "建设记录已保存；团队助手未启动" })).toContainText("连接执行 Provider 后可继续发送要求");
      const recordHeading = page.locator(".oc-acq-record-heading");
      await recordHeading.scrollIntoViewIfNeeded();
      await expect(recordHeading).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C063", step: "construction-persisted", visible: "整页刷新后恢复同一个建设记录 ID 与版本；助手未启动被说明为不影响记录，并给出连接 Provider 的下一步",
        authority: { construction_id: constructionId, revision: 2, assistant: "failed honestly; no provider" }, founder_review: "刷新恢复后能否立即理解当前建设状态、助手失败原因和下一步",
      });
    });

    expect(transport.filter((item) => item.method === "POST"
      && item.path === "/api/team/drafts/trd_system_e2e_review/decision" && item.status === 200)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "POST" && item.path === "/api/team/ops/tasksets" && item.status === 200)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "POST" && item.path === "/api/team/ops/runs" && item.status === 201)).toHaveLength(2);
    expect(transport.filter((item) => item.method === "POST" && item.path.startsWith("/api/team/ops/runs/")
      && item.path.endsWith("/promote") && item.status === 200)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "POST"
      && item.path === "/api/team/ops/learning/recommendation/decision" && item.status === 200)).toHaveLength(1);
  } finally {
    await attachJourneyEvidence(testInfo, "J07", mode, timeline, transport);
  }
});
