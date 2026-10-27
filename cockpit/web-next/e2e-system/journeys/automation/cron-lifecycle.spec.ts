import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J15 Founder 通过 Resident Provider 安排、验证并清理定时任务", journey({
  id: "J15", area: "automation", risk: "critical", cases: ["C140", "C141", "C142", "C143", "C144"],
}), async ({ page }, testInfo) => {
  test.setTimeout(600_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  const jobName = "系统 E2E 每日检查";
  const updatedName = "系统 E2E 工作日检查";
  const prompt = "检查本轮系统 E2E 证据是否完整，并输出一条可由 Founder 复核的结论。";
  const index = page.locator(".oc-m7-job-index");
  const detail = page.locator("article.oc-m7-job-detail");

  try {
    await test.step("C140 读取统一 Resident Provider 身份", async () => {
      await enter(page, "/?v=automation", "定时任务");
      await expect(page.getByText("RESIDENT PROVIDERS · 1", { exact: true })).toBeVisible();
      await expect(page.getByText("OC 维护统一定义和状态投影；Provider 负责调度、执行与结果留存。", { exact: true })).toBeVisible();
      await expect(index).toContainText("当前没有自动化");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C140", step: "resident-provider-ready", visible: "定时任务页从统一 Resident 投影显示 Provider 数量、职责边界与空自动化真相",
        authority: { provider_ref: "resident-provider://hermes", control_mode: "api-managed", offer: "automation.schedule" }, founder_review: "是否能区分 OC 的统一定义与 Provider 的真实执行责任",
      });
    });

    await test.step("C141 创建自包含任务并从 Authority 回读正文", async () => {
      await page.getByRole("button", { name: "＋ 安排任务" }).click();
      await expect(page.getByRole("heading", { name: "安排一项无人值守工作" })).toBeVisible();
      await page.getByLabel("任务名称 *").fill(jobName);
      await page.getByLabel("希望它完成什么 *").fill(prompt);
      await page.getByLabel("工作日 09:00").check();
      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/resident/automation/action");
      await page.getByRole("button", { name: "创建自动化" }).click();
      expect((await created).status()).toBe(200);
      await expect(page.getByRole("status")).toContainText("创建已生效");
      const job = index.getByRole("button", { name: new RegExp(jobName) });
      await expect(job).toContainText("Hermes · 0 9 * * 1-5");
      await job.click();
      await expect(page).toHaveURL(/job=resident-automation/);
      await expect(detail.getByRole("heading", { name: jobName })).toBeVisible();
      await expect(detail).toContainText(prompt);
      await expect(detail).toContainText("仅保留在运行记录");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C141", step: "schedule-created-and-read-back", visible: "任务经确认入口写入后，索引与按需详情显示工作日节奏、Hermes Agent、完整意图和本地结果去向",
        authority: { ref: "resident-automation://hermes/system-e2e-cron-01", schedule: "0 9 * * 1-5", deliver: "local", body: "on-demand" }, founder_review: "任务、节奏、执行宿主和结果去向是否足以避免无人值守误执行",
      });
    });

    await test.step("C142 立即运行并打开一次完整产物", async () => {
      await detail.getByRole("button", { name: "立即运行" }).click();
      const confirm = page.getByRole("alertdialog", { name: "确认自动化动作" });
      await expect(confirm).toContainText("会要求对应 Provider 立即开始一次执行");
      const ran = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/resident/automation/action");
      await confirm.getByRole("button", { name: "确认立即运行" }).click();
      expect((await ran).status()).toBe(200);
      await expect(page.getByRole("status")).toContainText("立即运行已生效");
      const history = detail.locator(".oc-m7-run-history");
      await expect(history.getByRole("heading", { name: "运行记录 · 1" })).toBeVisible();
      const run = history.getByRole("button").first();
      await expect(run).toContainText("128 tokens");
      await run.click();
      const output = history.locator("pre");
      await expect(output).toContainText("定时任务已在独立 Cron Session 中完成");
      await expect(detail).toContainText("已完成");
      await output.scrollIntoViewIfNeeded();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C142", step: "run-output-visible", visible: "立即运行经过二次确认，运行时间线显示一次 128-token 产物，正文按需打开且最近结果为 completed",
        authority: { ref: "resident-automation://hermes/system-e2e-cron-01", run_ref: "resident-run://hermes/system-e2e-cron-01/run-01.md", total_tokens: 128 }, founder_review: "运行反馈、历史和完整产物是否形成可信闭环，是否会把触发成功误作任务完成",
      });
    });

    await test.step("C143 暂停与恢复都经过确认并可刷新恢复", async () => {
      await detail.getByRole("button", { name: "暂停排期" }).click();
      let confirm = page.getByRole("alertdialog", { name: "确认自动化动作" });
      const paused = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/resident/automation/action");
      await confirm.getByRole("button", { name: "确认暂停" }).click();
      expect((await paused).status()).toBe(200);
      await expect(detail).toContainText("已暂停");
      await expect(detail).toContainText("等待恢复排期");
      await page.reload();
      await expect(detail).toContainText("当前已暂停");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C143", step: "paused-state-restored", visible: "暂停经过确认，任务显示已停用、等待恢复排期，整页刷新后仍为暂停",
        authority: { ref: "resident-automation://hermes/system-e2e-cron-01", enabled: false, provider_state: "paused" }, founder_review: "暂停的即时后果和持久状态是否清楚，是否仍会让人误以为下一班次会执行",
      });

      await detail.getByRole("button", { name: "恢复排期" }).click();
      confirm = page.getByRole("alertdialog", { name: "确认自动化动作" });
      const resumed = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/resident/automation/action");
      await confirm.getByRole("button", { name: "确认恢复" }).click();
      expect((await resumed).status()).toBe(200);
      await expect(detail).toContainText("已启用");
      await expect(detail.getByRole("button", { name: "暂停排期" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C143", step: "schedule-resumed", visible: "恢复经过确认，任务重新显示已启用和可再次暂停，既有运行记录仍保留",
        authority: { ref: "resident-automation://hermes/system-e2e-cron-01", enabled: true, provider_state: "enabled", retained_runs: 1 }, founder_review: "恢复后是否能明确下一班次重新生效，同时不丢失过去运行证据",
      });
    });

    await test.step("C144 修改节奏后删除任务并验证清理", async () => {
      await detail.getByRole("button", { name: "设置" }).click();
      await expect(page.getByRole("heading", { name: "调整自动化" })).toBeVisible();
      await page.getByLabel("任务名称 *").fill(updatedName);
      await page.getByLabel("每天 09:00").check();
      const updated = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/resident/automation/action");
      await page.getByRole("button", { name: "保存设置" }).click();
      expect((await updated).status()).toBe(200);
      await expect(detail.getByRole("heading", { name: updatedName })).toBeVisible();
      await expect(detail).toContainText("0 9 * * *");

      await detail.getByRole("button", { name: "删除" }).click();
      const confirm = page.getByRole("alertdialog", { name: "确认自动化动作" });
      await expect(confirm).toContainText("已有运行结果遵循宿主保留策略");
      const deleted = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/resident/automation/action");
      await confirm.getByRole("button", { name: "确认删除" }).click();
      expect((await deleted).status()).toBe(200);
      await expect(page).not.toHaveURL(/job=/);
      await expect(index).toContainText("当前没有自动化");
      await page.reload();
      await expect(index).toContainText("当前没有自动化");
      await expect(index.getByRole("button", { name: new RegExp(updatedName) })).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C144", step: "schedule-updated-then-deleted", visible: "名称与节奏修改从 Authority 回读；删除明确保留历史产物但释放任务，刷新后索引为空",
        authority: { ref: "resident-automation://hermes/system-e2e-cron-01", updated_schedule: "0 9 * * *", ownership: "released", active_jobs_after_cleanup: 0 }, founder_review: "修改回执与删除后果是否清楚，清理后是否不存在仍会触发的幽灵排期",
      });
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "GET", path: "/api/resident/automations", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/api/resident/automation", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/api/resident/automation-runs", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/api/resident/automation-run-output", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/api/resident/automation/action", status: 200 }),
    ]));
    expect(transport.filter((item) => item.method === "POST" && item.path === "/api/resident/automation/action")).toHaveLength(6);
  } finally {
    await attachJourneyEvidence(testInfo, "J15", mode, timeline, transport);
  }
});
