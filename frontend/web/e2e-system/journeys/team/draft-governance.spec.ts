import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

// 团队 is one member list (round one) grouped by origin (round two): 培养中, 我沉淀的, 内置.
// The stack seeds one pending add_profile draft (`release-auditor`, e2e/system/seed.py).
test("J07 Founder 在团队名册里找到成员的做法，并看到待决定的团队草案", journey({
  id: "J07", area: "team", risk: "high", cases: ["C064", "C065"],
}), async ({ page }, testInfo) => {
  test.setTimeout(900_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);

  try {
    await test.step("C064 从名册搜索内置成员并打开它的做法", async () => {
      await enter(page, "/?v=team", "团队");
      // The first screen is a card wall; 来源 narrows it to one origin (no search box on the first screen).
      await page.getByRole("combobox", { name: "来源" }).click();
      await page.getByRole("option", { name: "内置" }).click();
      await expect(page).toHaveURL(/v=team&group=builtin/);
      const architect = page.locator('.oc-collection [data-member-row="architect"]');
      await expect(architect).toBeVisible({ timeout: 10_000 });
      await architect.click();
      await expect(page).toHaveURL(/v=team&obj=role%3Aarchitect/);
      await expect(page.getByRole("link", { name: "返回全部团队" })).toBeVisible();
      await expect(page.getByRole("heading", { level: 1, name: "architect" })).toBeVisible();
      await expect(page.locator(".oc-team-object .oc-object__title .oc-status")).toHaveText("内置");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C064", step: "team-member-located", visible: "首屏按来源筛到「内置」，打开 architect 的卡片，详情标明它是内置成员，左上有返回全部团队",
        authority: { role: "architect", origin: "builtin", read: "GET /v1/team/roster" }, founder_review: "分组、搜索和成员详情是否构成清楚的发现路径",
      });
      const skill = page.locator(".oc-team-capability").filter({ hasText: "write-design-doc" });
      await expect(skill).toBeVisible();
      await skill.locator("summary").click();
      await expect(skill.locator("summary .oc-object-row__end")).toHaveText("做法");
      await expect(skill).toHaveAttribute("open", "");
      await enter(page, page.url(), "architect");
      await expect(page.locator(".oc-team-capability").filter({ hasText: "write-design-doc" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C064", step: "team-capability-discovered", visible: "architect 的「正文与能力」列出 write-design-doc 做法并能展开完整流程；刷新后仍在同一成员",
        authority: { role: "architect", capability: "skill:write-design-doc" }, founder_review: "成员与做法的层级是否自然，能否从职责快速找到能力及其流程",
      });
    });

    await test.step("C065 待决定的草案在「培养中」出现，Review 里有它的决定卡片", async () => {
      await enter(page, "/?v=team", "团队");
      // Candidates rank first on the card wall and say 培养中.
      const auditor = page.locator('.oc-collection [data-member-row="release-auditor"]');
      await expect(auditor).toContainText("培养中");
      await expect(auditor).toBeVisible();
      await auditor.click();
      await expect(page.getByRole("heading", { level: 1, name: "release-auditor" })).toBeVisible();
      await expect(page.getByText(/它还在培养中：草案「系统 E2E：补充发布审计职责」通过后成为正式成员/)).toBeVisible();
      const card = page.locator('.oc-resource-review[data-kind="draft"]').filter({ hasText: "验证创始人在 Cockpit Next 中审核真实 Team Draft 的闭环" });
      await expect(card).toBeVisible();
      await expect(card.getByRole("button", { name: "同意" })).toBeEnabled();
      await card.getByRole("button", { name: "看改动" }).click();
      await expect(card).toContainText("系统 E2E：补充发布审计职责");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C065", step: "team-draft-awaits-decision", visible: "培养中的成员说明它等哪份草案；右侧 Review 的团队草案卡片可以展开看改动并决定",
        authority: { draft: "trd_system_e2e_review", profile: "release-auditor", status: "pending" }, founder_review: "培养中、草案与决定入口之间的关系是否一眼看懂",
      });
    });
  } finally {
    await attachJourneyEvidence(testInfo, "J07", mode, timeline, transport);
  }
});
