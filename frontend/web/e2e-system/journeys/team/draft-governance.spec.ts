import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { clickMutationWithIdentityRetry } from "../../support/mutation";
import { enter, mode } from "../../support/persona";

test("J07 Founder 从 Team 能力发现走到治理", journey({
  id: "J07", area: "team", risk: "high", cases: ["C060", "C063", "C064"],
}), async ({ page }, testInfo) => {
  test.setTimeout(900_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const title = "系统 E2E：补充发布审计职责";
  observeTransport(page, transport);

  try {
    await test.step("C064 从 Team Role 目录发现并打开真实 Tool 合同", async () => {
      await enter(page, "/?v=team", "团队能力系统");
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
      await expect(page).toHaveURL(/team_view=tools&team_item=ctxg%3Av1%3A/);
      await expect(page.getByRole("heading", { level: 3, name: "look-up-library-docs" })).toBeVisible();
      await expect(page.getByRole("heading", { name: "调用参数" })).toBeVisible();
      await expect(page.getByText("无需参数。调用时传入空对象即可。", { exact: true })).toBeVisible();
      await expect(page.getByText(/只读目录；未签收执行合同/)).toBeVisible();
      await enter(page, page.url(), "look-up-library-docs");
      await expect(page.getByRole("heading", { level: 3, name: "look-up-library-docs" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C064", step: "team-capability-discovered", visible: "从 Team Role 目录搜索到 architect 的 look-up-library-docs，并打开可恢复的真实 Tool 参数合同",
        authority: { role: "architect", capability: "tool:look-up-library-docs", source: "compiled Team declarations" }, founder_review: "Role、Skill、Tool 的层级是否自然，能否从职责快速找到可调用能力及其边界",
      });
    });

    await test.step("C060 先审阅影响范围，再显式确认批准", async () => {
      await enter(page, "/?v=team&team_area=governance", "从候选判断到声明治理");
      const card = page.locator("article.oc-m8-review-card").filter({ hasText: title });
      await expect(card).toContainText("role_candidate");
      await expect(card).toContainText("批准后提交精确 Graph 变更");
      await expect(card).toContainText("system-e2e");
      const reviewed = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/team/draft-graph/review");
      await card.getByRole("button", { name: "批准晋级" }).click();
      const reviewResponse = await reviewed;
      expect(reviewResponse.status()).toBe(200);
      expect(reviewResponse.request().postDataJSON()).toEqual({ draft_id: "trd_system_e2e_review" });
      const reviewPayload = await reviewResponse.json() as { review?: { review_digest?: string; subject_digest?: string; release_digest?: string; evaluation?: Record<string, unknown> } };
      expect(reviewPayload.review?.review_digest).toMatch(/^sha256:[0-9a-f]{64}$/);
      expect(reviewPayload.review?.subject_digest).toMatch(/^sha256:[0-9a-f]{64}$/);
      expect(reviewPayload.review?.release_digest).toMatch(/^sha256:[0-9a-f]{64}$/);
      expect(reviewPayload.review?.evaluation).toMatchObject({ op: "add_profile", profile: "release-auditor" });

      const dialog = page.getByRole("alertdialog", { name: "确认团队治理动作" });
      await expect(dialog).toContainText(`确认 批准 · ${title}`);
      await expect(dialog).toContainText("精确 Graph 变更及其发布");
      await expect(dialog).toContainText(String(reviewPayload.review?.review_digest));
      await checkpoint(page, testInfo, timeline, {
        case_id: "C060", step: "explicit-confirmation", visible: "批准前展示精确 Graph 审查摘要、不可替换 digest 与发布边界",
        authority: { draft_id: "trd_system_e2e_review", state: "pending", review_digest: reviewPayload.review?.review_digest }, founder_review: "精确变更摘要与二次确认是否足以支持一次严肃治理判断",
      });

      const response = await clickMutationWithIdentityRetry(
        page,
        (candidate) => candidate.request().method() === "POST"
          && new URL(candidate.url()).pathname === "/v1/team/draft-decision",
        () => dialog.getByRole("button", { name: "确认写入" }).click(),
      );
      expect(response.status()).toBe(200);
      expect(response.request().postDataJSON()).toMatchObject({
        draft_id: "trd_system_e2e_review",
        decision: "approve",
        reviewed_digest: reviewPayload.review?.review_digest,
      });
      const payload = await response.json() as {
        ok?: boolean;
        result?: { approved_digest?: string; outbox?: string };
        graph?: { outbox?: string; native?: { committed?: boolean; requested?: boolean; desired?: boolean } };
      };
      expect(payload.ok).toBe(true);
      expect(payload.result).toMatchObject({ approved_digest: reviewPayload.review?.review_digest, outbox: "pending" });
      expect(payload.graph).toMatchObject({ outbox: "requested", native: { committed: true, requested: true } });

      const approvalReceipt = page.getByRole("status").filter({ hasText: "批准已记录" });
      await expect(approvalReceipt).toContainText("trd_system_e2e_review");
      await expect(approvalReceipt).toContainText("精确 Graph 已提交");
      await expect(approvalReceipt).toContainText(/发布(已进入 desired|请求已登记)/);
      await expect(card).toHaveCount(0);
      await approvalReceipt.scrollIntoViewIfNeeded();
      await expect(approvalReceipt).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C060", step: "approved-with-receipt", visible: "待审卡片消失；Authority 回执明确写出精确 Graph 已提交且发布请求已登记",
        authority: { status: "approved", graph_outbox: "requested", committed: true, release_requested: true }, founder_review: "批准结果是否准确区分已提交、已请求发布与最终 serving 状态",
      });
    });

    await test.step("C060 刷新后保持已裁决，不能重复批准", async () => {
      await enter(page, page.url(), "从候选判断到声明治理");
      await expect(page.getByRole("heading", { name: "从候选判断到声明治理" })).toBeVisible();
      await expect(page.locator("article.oc-m8-review-card").filter({ hasText: title })).toHaveCount(0);
      const emptyDraftQueue = page.getByText("没有待审核 Draft。", { exact: true });
      await emptyDraftQueue.scrollIntoViewIfNeeded();
      await expect(emptyDraftQueue).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C060", step: "decision-persisted", visible: "整页刷新后 Draft 不再出现在待审队列",
        authority: { status: "approved", repeat_decision: "unavailable" }, founder_review: "刷新后的队列是否让已处理与待处理边界一目了然",
      });
    });

    await test.step("C063 Session 来源消费只存在于 Agent 知识同步", async () => {
      await expect(page.getByText("来源证据由 Agent 知识同步进入 Team Draft", { exact: false })).toBeVisible();
      await expect(page.locator(".oc-learning, .oc-learning-review, .oc-learning-recommendations")).toHaveCount(0);
      await expect(page.getByRole("link", { name: "知识同步", exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C063", step: "session-learning-retired", visible: "Team 治理页只消费 Reconciliation 生成的 Draft，并明确把 Session 来源采集收敛到 Agent 知识同步",
        authority: { source_owner: "reconciliation", team_session_learning_writer: false }, founder_review: "页面是否消除了第二套 Session 学习任务和推荐状态机",
      });
    });

    // The Draft id now travels in the body; only one decision is posted.
    expect(transport.filter((item) => item.method === "POST"
      && item.path === "/v1/team/draft-decision" && item.status === 200)).toHaveLength(1);
  } finally {
    await attachJourneyEvidence(testInfo, "J07", mode, timeline, transport);
  }
});
