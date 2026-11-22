import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J07 Founder 从 Team Role 目录发现能力", journey({
  id: "J07", area: "team", risk: "high", cases: ["C064"],
}), async ({ page }, testInfo) => {
  test.setTimeout(900_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);

  try {
    await test.step("C064 从 Team Role 目录发现并打开真实 Skill 流程", async () => {
      await enter(page, "/?v=team", "团队能力系统");
      await expect(page.getByRole("tree", { name: "Team Role 目录" })).toBeVisible();
      await page.getByRole("searchbox", { name: "搜索 Role 或成员能力" }).fill("write-design-doc");
      const architect = page.getByRole("treeitem", { name: /architect/i });
      await expect(architect).toBeVisible({ timeout: 10_000 });
      await architect.click();
      await expect(page.getByRole("heading", { name: "architect", exact: true })).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C064", step: "team-role-located", visible: "Role 目录经过搜索只保留相关 Team/Role；选择 architect 后展示同一路径下的职责详情",
        authority: { role: "architect", topology: "Team → Role" }, founder_review: "搜索、目录职责定位和 Role 详情身份是否构成清楚的发现路径",
      });
      await page.getByRole("navigation", { name: /architect Role 分区/ }).getByRole("link", { name: /Skills/ }).click();
      const skill = page.getByRole("button", { name: /write-design-doc/ });
      await expect(skill).toBeVisible();
      await skill.scrollIntoViewIfNeeded();
      await expect(skill).toBeInViewport();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C064", step: "team-role-capability-located", visible: "architect 详情列出所属 Skill；目标 Skill 完整进入视口",
        authority: { role: "architect", capability: "skill:write-design-doc", topology: "Team → Role → capability member" }, founder_review: "搜索、目录职责定位和能力成员是否共同构成清楚的发现路径",
      });
      await skill.click();
      await expect(page).toHaveURL(/team_view=skills&team_item=ctxg%3Av1%3A/);
      await expect(page.getByRole("heading", { level: 3, name: "write-design-doc" })).toBeVisible();
      await expect(page.getByRole("heading", { name: "完整执行流程" })).toBeVisible();
      await enter(page, page.url(), "write-design-doc");
      await expect(page.getByRole("heading", { level: 3, name: "write-design-doc" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C064", step: "team-capability-discovered", visible: "从 Team Role 目录搜索到 architect 的 write-design-doc，并打开可恢复的完整 Skill 流程",
        authority: { role: "architect", capability: "skill:write-design-doc", source: "compiled Team declarations" }, founder_review: "Role 与 Skill 的层级是否自然，能否从职责快速找到能力及其流程",
      });
    });
  } finally {
    await attachJourneyEvidence(testInfo, "J07", mode, timeline, transport);
  }
});
