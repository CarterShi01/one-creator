import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J13 Founder 从 PC 对话携带消息或执行现场上下文进入同一 Resident 控制面", journey({
  id: "J13", area: "assistant", risk: "critical", cases: ["C120", "C121"],
}), async ({ page }, testInfo) => {
  test.setTimeout(150_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  const target = "execution://system-e2e/task-2/session-1";

  try {
    await test.step("C120 深链保留执行上下文，并以同一 Resident 会话入口开始", async () => {
      await enter(page, `/?v=assistant&assistant_target=${encodeURIComponent(target)}`, "Resident Hermes");
      await page.getByRole("button", { name: "＋ 新会话" }).click();
      await expect(page).toHaveURL(/assistant_target=execution%3A%2F%2Fsystem-e2e%2Ftask-2%2Fsession-1/);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C120", step: "execution-context-preserved-in-resident-entry",
        visible: "PC 对话深链保留 execution target；没有跳到另一套聊天或运行中心状态。",
        authority: { context_ref: target, conversation_owner: "Resident Hermes", copied_execution_transcript: false },
        founder_review: "从一个现场转入对话时，上下文是否明确且仍可回到同一连续对话能力。",
      });
    });

    await test.step("C121 首轮提交把 target 交给 Resident，而不是浏览器本地处理", async () => {
      const composer = page.getByLabel("给 Resident Hermes 发消息");
      await composer.fill("请读取现场进度，并说明下一步可执行操作。");
      const sent = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/assistant/turns");
      await page.getByRole("button", { name: "发送" }).click();
      const request = (await sent).request();
      const body = request.postDataJSON() as { action_target_ref?: string };
      expect(body.action_target_ref).toBe(target);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C121", step: "target-delivered-to-shared-resident-command-path",
        visible: "首轮对话请求携带 execution context，后续控制由 Resident 经 OC MCP 处理。",
        authority: { transport: "/api/assistant/turns", action_target_ref: target, command_owner: "OC MCP / Hands" },
        founder_review: "PC 与手机是否共享同一对话控制路径，而非各自拼接一套现场操作。",
      });
    });
  } finally {
    await attachJourneyEvidence(testInfo, "J13", mode, timeline, transport);
  }
});
