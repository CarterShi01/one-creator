import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

// The previous native scheduler lifecycle is preserved in the legacy test archive.
test("J15 独立产品没有 Provider 时不伪造自动化执行权", journey({
  id: "J15", area: "automation", risk: "critical", cases: ["C140", "C141", "C142", "C143", "C144"],
}), async ({ page }, testInfo) => {
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await enter(page, "/?v=automation&automation_view=schedules", "定时");
    // The automation page composes these two OC App reads in the browser.
    const providersResponse = await page.context().request.get("/v1/resident/providers");
    expect(providersResponse.ok()).toBeTruthy();
    const providers = await providersResponse.json() as { providers: unknown[]; partial?: boolean };
    expect(providers.providers).toEqual([]);
    expect(providers.partial ?? false).toBe(false);
    const automationsResponse = await page.context().request.get("/v1/resident/automations?limit=500");
    expect(automationsResponse.ok()).toBeTruthy();
    const automations = await automationsResponse.json() as { automations: unknown[]; partial?: boolean };
    expect(automations.automations).toEqual([]);
    expect(automations.partial ?? false).toBe(false);
    await expect(page.getByText("还没有 Agent 登记定时任务。", { exact: true })).toBeVisible();
    await expect(page.getByText("没有 Agent 在线", { exact: true })).toBeVisible();
    await expect(page.getByText("当前没有启用的自动化。", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "＋ 安排任务" })).toHaveCount(0);
    for (const name of ["立即运行", "暂停排期", "恢复排期", "删除", "保存设置"]) {
      await expect(page.getByRole("button", { name, exact: true })).toHaveCount(0);
    }
    await page.reload();
    await expect(page.getByText("还没有 Agent 登记定时任务。", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "＋ 安排任务" })).toHaveCount(0);
    for (const [case_id, step] of [["C140", "empty-provider-truth"], ["C141", "create-disabled"], ["C142", "no-native-start"], ["C143", "no-pause-resume-authority"], ["C144", "refresh-preserves-empty-state"]]) {
      await checkpoint(page, testInfo, timeline, {
        case_id: case_id!, step: step!, visible: "产品空 Provider 列表与真实空自动化一致，刷新后仍不可创建、启动或更改外部排期。",
        authority: { providers: 0, automations: 0, native_control: false },
        founder_review: "是否诚实区分无上报与执行成功，不提供固定执行引擎控制入口",
      });
    }
    expect(transport.some((entry) => entry.method === "GET" && entry.path === "/v1/resident/providers" && entry.status === 200)).toBe(true);
    expect(transport.some((entry) => entry.method === "GET" && entry.path === "/v1/resident/automations" && entry.status === 200)).toBe(true);
    expect(transport.filter((entry) => entry.method !== "GET" && entry.path.startsWith("/v1/resident/"))).toEqual([]);
  } finally {
    await attachJourneyEvidence(testInfo, "J15", mode, timeline, transport);
  }
});
