import { expect, test, type Page } from "@playwright/test";
import type { RuntimeOnboarding } from "@oc/contract/runtime-onboarding";
import type { RuntimeCenterPage } from "@oc/contract/runtime-center";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";
import { ensureStudioLanding, realRuntimeTargets, runRealSession, type RealSessionReceipt } from "../../support/real-runtime";

test("J11 Founder 从 Cockpit Next 进入三台真实机器并获得真实模型结果", journey({
  id: "J11", area: "automation", risk: "critical", cases: ["C100", "C101", "C102", "C103", "C104", "C105"],
  smoke: true, modes: ["full"], evidence: "real-agent",
}), async ({ page, context }, testInfo) => {
  test.skip(mode !== "full", "J11 deliberately has no mock substitute");
  test.setTimeout(1_200_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const targets = realRuntimeTargets();
  const receipts: RealSessionReceipt[] = [];
  let studio: Page | undefined;
  observeTransport(page, transport);

  try {
    await test.step("C100 Full 前置必须是三台已关联且具备目标 Harness 的在线 Host", async () => {
      await enter(page, "/?v=onboarding&system=health&health_view=connections", "连接诊断");
      const response = await page.request.get("/api/runtime/onboarding");
      expect(response.ok()).toBe(true);
      const onboarding = await response.json() as RuntimeOnboarding;
      for (const target of targets) {
        const host = onboarding.hosts.find((item) => item.ref.replace(/^host:\/\//, "") === target.hostId);
        expect(host, `${target.label} Host must be visible to the Founder`).toBeTruthy();
        expect(host).toMatchObject({ online: true, machine_ref: target.machineRef });
        const aliases = target.harness === "codex-native" ? ["codex-native", "native-codex"] : ["pi", "pi-native", "native-pi"];
        expect(host!.checks.some((item) => aliases.includes(item.harness) && item.usable)).toBe(true);
      }
      await checkpoint(page, testInfo, timeline, {
        case_id: "C100", step: "three-real-hosts-ready", visible: "连接诊断显示核心机、北京和新加坡二号均在线并具备目标 Agent 能力",
        authority: { topology: targets.map(({ label, machineRef, harness }) => ({ label, machine_ref: machineRef, harness, online: true })) },
        founder_review: "三台机器的身份、在线状态、OC Machine 关联与 Agent 可用性是否一眼可判断",
      });
    });

    await test.step("从 Cockpit Next 的执行现场可见入口进入真实 Studio", async () => {
      await page.getByRole("link", { name: "工作台", exact: true }).click();
      await expect(page.getByRole("heading", { name: "全部现场" })).toBeVisible();
      await page.getByRole("link", { name: "执行现场", exact: true }).click();
      await expect(page.getByRole("heading", { name: "执行现场" })).toBeVisible();
      const studioUrl = /^https:\/\/studio\.enjoyapier\.cloud(?:\/|$)/;
      for (let attempt = 1; attempt <= 3; attempt += 1) {
        const opened = context.waitForEvent("page");
        await page.getByRole("link", { name: /在新窗口打开/ }).click();
        const candidate = await opened;
        try {
          // A real user retries the same visible entry when the public edge
          // drops the initial navigation.  Do not replace this with a direct
          // Session API call: the Cockpit -> Studio boundary is under test.
          await expect.poll(() => studioUrl.test(candidate.url()), {
            timeout: 45_000, intervals: [500, 1_000, 2_000, 5_000],
            message: "Cockpit 新窗口应提交到公开 Studio URL",
          }).toBe(true);
          studio = candidate;
          break;
        } catch (error) {
          await candidate.close();
          if (attempt === 3) throw error;
        }
      }
      expect(studio, "Cockpit visible Studio entry must recover").toBeTruthy();
      await ensureStudioLanding(studio!);
    });

    for (const [index, target] of targets.entries()) {
      const caseId = (["C101", "C102", "C103"] as const)[index];
      await test.step(`${caseId} 在 ${target.label} 运行真实 ${target.harness} Session`, async () => {
        const receipt = await runRealSession(studio!, target);
        receipts.push(receipt);
        await checkpoint(page, testInfo, timeline, {
          case_id: caseId, step: `${target.label}-real-model-response`,
          visible: `${target.label} 的真实 ${target.harness} Session 返回正确的语义计算结果`,
          authority: { session_ref: `omnigent-session://${receipt.id}`, machine_ref: receipt.machineRef,
            harness: receipt.harness, total_tokens: receipt.totalTokens, models: receipt.modelNames },
          founder_review: `从 Cockpit 进入 ${target.label} 后，机器、Agent、工作目录和模型回复是否符合选择`,
        }, { screenshot: false });
      });
    }

    await test.step("C104 Cockpit 运行中心必须恢复三条真实 Session 的精确落点", async () => {
      await studio!.close();
      await page.getByRole("link", { name: "返回运行中心", exact: true }).click();
      await expect(page.getByRole("heading", { name: "全部现场" })).toBeVisible();
      await expect.poll(async () => {
        const response = await page.request.get("/api/runtime-center?limit=100");
        if (!response.ok()) return false;
        const center = await response.json() as RuntimeCenterPage;
        return receipts.every((receipt) => center.sessions.some((session) => session.ref.replace(/^omnigent-session:\/\//, "") === receipt.id
          && session.machine_ref === receipt.machineRef && session.harness === receipt.harness));
      }, { timeout: 120_000, intervals: [2_000, 5_000, 10_000] }).toBe(true);
      await page.getByRole("button", { name: "刷新现场", exact: true }).click();
      for (const receipt of receipts) await expect(page.getByText(receipt.id.slice(-8), { exact: false }).first()).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C104", step: "runtime-center-reconciled", visible: "运行中心在刷新后显示三条真实 Session 及各自 Machine、Agent 和 Workspace",
        authority: { sessions: receipts.map(({ id, machineRef, harness }) => ({ ref: `omnigent-session://${id}`, machine_ref: machineRef, harness })) },
        founder_review: "三条现场是否能区分，是否存在跨机器静默回退或模糊的 Agent 标识",
      });
    });

    await test.step("C105 真实模型证据必须同时具备语义结果与非零 token", async () => {
      expect(receipts).toHaveLength(3);
      expect(receipts.every((item) => item.totalTokens > 0 && item.modelNames.length > 0)).toBe(true);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C105", step: "semantic-and-metered-evidence", visible: "Codex 与两条 Pi 路径均有模型回复、非零 token 和模型标识",
        authority: { runs: receipts.map(({ id, label, totalTokens, modelNames }) => ({ session_suffix: id.slice(-8), label, total_tokens: totalTokens, models: modelNames })) },
        founder_review: "模型回答是否确实来自选定现场；用量证据是否足以排除静态假回复",
      });
    });

    await test.step("只通过运行中心结束本轮创建的三个现场", async () => {
      const search = page.getByRole("searchbox", { name: "查找现场" });
      for (const receipt of receipts) {
        await search.fill(receipt.id.slice(-8));
        const card = page.locator("article").filter({ hasText: receipt.id.slice(-8) }).first();
        await expect(card).toBeVisible();
        await card.getByRole("button", { name: "结束现场" }).click();
        const dialog = page.getByRole("alertdialog", { name: "确认运行操作" });
        await expect(dialog).toContainText("结束现场");
        let archiveStatus = 0;
        for (let attempt = 1; attempt <= 3; attempt += 1) {
          const archived = page.waitForResponse((response) => response.request().method() === "POST"
            && new URL(response.url()).pathname.startsWith("/api/runtime/sessions/")
            && new URL(response.url()).pathname.endsWith("/archive"));
          await dialog.getByRole("button", { name: "确认执行" }).click();
          const response = await archived;
          archiveStatus = response.status();
          if (response.ok()) break;
          await expect(page.getByRole("alert"), `archive failure ${archiveStatus} must be visible before retry`)
            .toBeVisible();
        }
        expect(archiveStatus, "visible archive retry must recover a transient Runtime tunnel failure")
          .toBeGreaterThanOrEqual(200);
        expect(archiveStatus).toBeLessThan(300);
        await expect(card).toHaveCount(0);
      }
      await search.fill("");
    });
  } finally {
    if (studio && !studio.isClosed()) await studio.close();
    await attachJourneyEvidence(testInfo, "J11", mode, timeline, transport);
  }
});
