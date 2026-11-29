import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, persona } from "../../support/persona";

const taskId = "9002";

test("J16 Founder 从等待回答到停止形成真实 Agent 租约控制闭环", journey({
  id: "J16", area: "work", risk: "critical", cases: ["C150", "C151"], smoke: true,
  modes: ["contract"], evidence: "contract",
}), async ({ page }, testInfo) => {
  test.setTimeout(420_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  const href = `/?v=work&work_view=dag&project=${encodeURIComponent(persona.project)}&task=${taskId}&sel=${taskId}`;

  // Round one moved the lease controls onto the resource page: the question is
  // answered on its Review card, and 补充说明 / 暂停 / 停止 are ribbon commands.
  const ribbon = (title: string) => page.getByRole("toolbar", { name: "功能区" }).getByRole("button", { name: title, exact: true });
  const control = (action: string) => page.waitForResponse((response) => response.request().method() === "POST"
    && new URL(response.url()).pathname === "/v1/work/lease/control"
    && response.request().postDataJSON()?.action === action);

  try {
    await enter(page, href, "系统 E2E：Agent 租约控制");
    const lease = page.getByRole("region", { name: "Agent 执行" });
    await expect(lease.locator("header strong")).toHaveText("等你回答");
    await expect(lease).toContainText("codex");
    await expect(lease.locator(".oc-m5-lease-question")).toContainText("接下来优先处理哪一部分？");
    const question = page.locator('.oc-resource-review[data-kind="question"]').filter({ hasText: "接下来优先处理哪一部分？" });
    await expect(question.getByRole("button", { name: "先修复安装链路" })).toBeVisible();
    await checkpoint(page, testInfo, timeline, {
      case_id: "C150", step: "waiting-question-visible",
      visible: "真实 Work 租约显示持有 Agent 与等待回答的问题；右侧 Review 的提问卡片给出两项可选答案",
      authority: { project: persona.project, task_id: taskId, lease_state: "waiting_human" },
      founder_review: "等待人的原因、持有者和回答入口是否清晰",
    });

    const answered = page.waitForResponse((response) => response.request().method() === "POST"
      && new URL(response.url()).pathname === "/v1/work/lease/answer");
    await question.getByRole("button", { name: "先修复安装链路" }).click();
    expect((await answered).status()).toBe(200);
    await expect(lease.locator("header strong")).toHaveText("进行中");
    await expect(question).toHaveCount(0);

    const steered = control("steer");
    await ribbon("补充说明").click();
    const note = page.getByRole("dialog", { name: "补充说明" });
    await note.getByLabel("补充说明").fill("先完成安装包验收，再继续发布");
    await note.getByLabel(/同时作为新方向发给正在做的 Agent/).check();
    await note.getByRole("button", { name: "补充", exact: true }).click();
    expect((await steered).status()).toBe(200);
    await expect(lease).toContainText("当前方向：先完成安装包验收，再继续发布");
    const paused = control("pause");
    await ribbon("暂停").click();
    expect((await paused).status()).toBe(200);
    await expect(lease).toContainText("已要求暂停");
    // A paused lease exposes the explicit continue action.
    const resumed = control("resume");
    await ribbon("继续").click();
    expect((await resumed).status()).toBe(200);
    // Wait for the refreshed lease revision before issuing the next CAS-protected instruction.
    await expect(lease).not.toContainText("已要求暂停");
    await ribbon("停止").click();
    const confirm = page.getByRole("alertdialog", { name: "停止「系统 E2E：Agent 租约控制」？" });
    await expect(confirm).toContainText("阻止整件事继续领取");
    await expect(confirm).toContainText("不保证已即时停止外部操作");
    const stopped = control("stop");
    await confirm.getByRole("button", { name: "停止", exact: true }).click();
    expect((await stopped).status()).toBe(200);
    await expect(lease).toContainText("尚未被任何 Agent 领取");

    const authority = await page.request.get(`/v1/work/task?project=${encodeURIComponent(persona.project)}&task_id=${taskId}`);
    expect(authority.ok()).toBe(true);
    const task = await authority.json() as { status?: string };
    expect(task.status).toBe("blocked");
    await checkpoint(page, testInfo, timeline, {
      case_id: "C151", step: "answer-steer-pause-resume-stop",
      visible: "回答后租约恢复，方向与暂停指令可见，确认停止后任务进入卡住且不再显示活动租约",
      authority: { project: persona.project, task_id: taskId, task_status: task.status },
      founder_review: "指令何时送达以及停止后果是否符合非即时 Agent 控制模型",
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "GET", path: "/v1/work/lease", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/work/lease/answer", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/work/lease/control", status: 200 }),
    ]));
  } finally {
    await attachJourneyEvidence(testInfo, "J16", "contract", timeline, transport);
  }
});
