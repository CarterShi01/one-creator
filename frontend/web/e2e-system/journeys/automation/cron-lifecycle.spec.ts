import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

// The previous external scheduler lifecycle is preserved in the legacy test archive.
// OC now owns schedule data and creates Tasks when a caller settles a due slot;
// Agent-side schedules remain a separate, read-only projection.
test("J15 没有 Provider 时区分 OC 定时与 Agent 执行权", journey({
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
    await expect(page.getByText("还没有定时。设一条，到点时 OC 会建一个任务，交给托管的电脑去做。比如：", { exact: true })).toBeVisible();
    await expect(page.getByText("没有 Agent 报上来的定时。", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "＋ 新建定时" })).toBeVisible();
    for (const name of ["立即运行", "暂停排期", "恢复排期", "删除", "保存设置"]) {
      await expect(page.getByRole("button", { name, exact: true })).toHaveCount(0);
    }
    await page.getByRole("button", { name: "＋ 新建定时" }).click();
    await expect(page.getByRole("form", { name: "新建定时" })).toBeVisible();
    await expect(page.getByText("没有 Agent 报上来的定时。", { exact: true })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("form", { name: "新建定时" })).toBeVisible();
    await page.getByRole("button", { name: "取消", exact: true }).click();
    await expect(page.getByText("还没有定时。设一条，到点时 OC 会建一个任务，交给托管的电脑去做。比如：", { exact: true })).toBeVisible();
    await expect(page.getByText("没有 Agent 报上来的定时。", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "＋ 新建定时" })).toBeVisible();
    for (const [case_id, step] of [["C140", "empty-provider-truth"], ["C141", "oc-schedule-creation-available"], ["C142", "no-agent-run-control"], ["C143", "no-agent-pause-resume-authority"], ["C144", "refresh-preserves-unsaved-form-without-write"]]) {
      await checkpoint(page, testInfo, timeline, {
        case_id: case_id!, step: step!, visible: "OC 自己的定时仍可新建，刷新保留未提交表单且取消后回到空态；Agent 上报区如实为空，没有外部执行控制。",
        authority: { providers: 0, agent_automations: 0, oc_schedule_creation: true, unsaved_schedule_writes: 0, agent_control: false },
        founder_review: "是否清楚区分 OC 保存并结算的定时，与 Agent 自己运行且只读上报的定时",
      });
    }
    expect(transport.some((entry) => entry.method === "GET" && entry.path === "/v1/resident/providers" && entry.status === 200)).toBe(true);
    expect(transport.some((entry) => entry.method === "GET" && entry.path === "/v1/resident/automations" && entry.status === 200)).toBe(true);
    expect(transport.filter((entry) => entry.method !== "GET" && entry.path.startsWith("/v1/resident/"))).toEqual([]);
    expect(transport.filter((entry) => entry.method !== "GET" && entry.path.startsWith("/v1/automation/schedules"))).toEqual([]);
  } finally {
    await attachJourneyEvidence(testInfo, "J15", mode, timeline, transport);
  }
});
