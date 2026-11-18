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

  try {
    await enter(page, href, "依赖图");
    const lease = page.getByRole("region", { name: "Agent 执行" });
    await expect(lease.locator("header strong")).toHaveText("等你回答");
    await expect(lease).toContainText("codex");
    const question = lease.getByRole("form", { name: "回答 Agent 的问题" });
    await expect(question).toContainText("接下来优先处理哪一部分？");
    await checkpoint(page, testInfo, timeline, {
      case_id: "C150", step: "waiting-question-visible",
      visible: "真实 Work 租约显示持有 Agent、等待回答的问题和两项可选答案",
      authority: { project: persona.project, task_id: taskId, lease_state: "waiting_human" },
      founder_review: "等待人的原因、持有者和回答入口是否清晰",
    });

    await question.getByRole("button", { name: "先修复安装链路" }).click();
    await question.getByRole("button", { name: "发送回答" }).click();
    await expect(lease.locator("header strong")).toHaveText("进行中");
    await expect(lease.getByRole("form", { name: "回答 Agent 的问题" })).toHaveCount(0);

    await lease.getByRole("button", { name: "改方向" }).click();
    await lease.getByLabel(/新的方向/).fill("先完成安装包验收，再继续发布");
    await lease.getByRole("button", { name: "发送方向" }).click();
    await expect(lease).toContainText("当前方向：先完成安装包验收，再继续发布");
    await lease.getByRole("button", { name: "暂停" }).click();
    await expect(lease).toContainText("已要求暂停");
    const resumed = page.waitForResponse((response) => response.request().method() === "POST"
      && new URL(response.url()).pathname === "/v1/work/lease/control"
      && response.request().postDataJSON()?.action === "resume");
    await lease.getByRole("button", { name: "继续" }).click();
    expect((await resumed).status()).toBe(200);
    // Wait for the refreshed lease revision, not merely for the mutation to
    // stop being pending, before issuing the next CAS-protected instruction.
    await expect(lease.getByRole("button", { name: "暂停" })).toBeVisible();
    await expect(lease).not.toContainText("已要求暂停");
    await lease.getByRole("button", { name: "停止" }).click();
    const confirm = page.getByRole("alertdialog", { name: "确认停止" });
    await expect(confirm).toContainText("Task 会被标记为阻塞");
    const stopped = page.waitForResponse((response) => response.request().method() === "POST"
      && new URL(response.url()).pathname === "/v1/work/lease/control"
      && response.request().postDataJSON()?.action === "stop");
    await confirm.getByRole("button", { name: "确认停止" }).click();
    expect((await stopped).status()).toBe(200);
    await expect(lease).toContainText("尚未被任何 Agent 领取");

    const authority = await page.request.get(`/v1/work/task?project=${encodeURIComponent(persona.project)}&task_id=${taskId}`);
    expect(authority.ok()).toBe(true);
    const task = await authority.json() as { status?: string };
    expect(task.status).toBe("blocked");
    await checkpoint(page, testInfo, timeline, {
      case_id: "C151", step: "answer-steer-pause-resume-stop",
      visible: "回答后租约恢复，方向与暂停指令可见，确认停止后任务进入阻塞且不再显示活动租约",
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
