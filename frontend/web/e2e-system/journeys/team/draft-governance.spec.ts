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
  } finally {
    await attachJourneyEvidence(testInfo, "J07", mode, timeline, transport);
  }
});
