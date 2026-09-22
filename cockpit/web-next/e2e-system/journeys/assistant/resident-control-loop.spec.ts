import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J05 Founder 在 Resident 助理中完成可恢复、可控制的一组真实交互", journey({
  id: "J05", area: "assistant", risk: "critical", cases: ["C040", "C041", "C042", "C043"],
}), async ({ page }, testInfo) => {
  test.setTimeout(150_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  const composer = () => page.getByLabel("给 Resident Hermes 发消息");
  let residentSessionUrl = "";
  let residentSessionId = "";
  let approvalRunId = "";

  try {
    await test.step("C040 新建一条 Provider-native Resident Session", async () => {
      await enter(page, "/?v=chat", "Resident Hermes");
      await page.getByRole("button", { name: "＋ 新会话" }).click();
      await expect(page.getByRole("heading", { name: "有什么需要我替你处理？" })).toBeVisible();
      await composer().fill("请演练一次需要 Founder 批准的 review，并保留收据");
      const started = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/assistant/turns");
      await page.getByRole("button", { name: "发送" }).click();
      const response = await started;
      expect(response.status()).toBe(201);
      const payload = await response.json() as { run_id?: string; session_id?: string };
      expect(payload.run_id).toMatch(/^run_resident_\d+$/);
      approvalRunId = payload.run_id ?? "";
      expect(payload.session_id).toMatch(/^oc_cockpit_[a-f0-9]{32}$/);
      residentSessionId = payload.session_id ?? "";
      await expect(page).toHaveURL(/assistant_session=oc_cockpit_/);
      await expect(page.getByText(payload.session_id ?? "missing", { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C040", step: "native-session-and-run-created", visible: "新会话获得 Hermes 原生 Session ID，首轮获得独立 run ID 并进入选中会话",
        authority: { provider: "Resident Hermes", session_id: payload.session_id, run_id: payload.run_id, storage: "Hermes SessionDB" },
        founder_review: "新会话、Session 身份和当前运行状态是否清楚，是否像一个连续可返回的工作现场",
      });
    });

    await test.step("C041 按顺序展示推理、工具和批准中断", async () => {
      const approval = page.getByRole("region", { name: "待批准" });
      await expect(approval).toContainText("允许本次写入 Founder review 收据");
      await expect(page.getByText("推理过程", { exact: true })).toBeVisible();
      const trace = page.getByRole("region", { name: "执行轨迹" });
      await expect(trace).toContainText("发现 OC 能力入口");
      await expect(trace).toContainText("已完成");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C041", step: "ordered-stream-paused-for-approval", visible: "SSE 时间线按推理 → Contexture discover 工具 → 待批准顺序展示，运行没有被伪装成完成",
        authority: { run_id: approvalRunId, event_transport: "SSE", pending_approval_id: "approval_resident_1", tool: "mcp__oc_app__contexture_discover" },
        founder_review: "推理与工具是否既可审计又不过度干扰，对有后果动作的暂停是否足够醒目",
      });

      const approved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/assistant/runs/${approvalRunId}/approval`);
      await approval.getByRole("button", { name: "仅这次" }).click();
      expect((await approved).status()).toBe(200);
      await expect(page.getByText("已完成本次 Founder review 演练，并保留可追溯收据。", { exact: true }).last()).toBeVisible();
      await expect(trace).toContainText("读取或执行 OC 能力");
      await expect(trace).toContainText("128 tokens");
      residentSessionUrl = page.url();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C041", step: "stream-completed-with-receipt", visible: "仅授权这一次后继续 invoke、显示工具结果、token 用量和最终回复",
        authority: { run_id: approvalRunId, approval_choice: "once", receipt_id: "receipt_system_e2e_assistant", status: "completed", total_tokens: 128 },
        founder_review: "批准后的继续执行、工具回执和最终答复能否组成可信的一条证据链",
      });
    });

    await test.step("C043 获批的 Provider 写入可在 Notebook 所有人页面读取", async () => {
      await page.goto("/?v=memory&knowledge=notebook&notebook=source");
      await expect(page.getByRole("heading", { level: 1, name: "人的笔记" })).toBeVisible();
      await page.getByRole("searchbox", { name: "查找人的笔记" }).fill("system-e2e");
      const note = page.getByRole("button", { name: /deposit\.md/ }).filter({ hasText: "inbox/system-e2e/" });
      await expect(note).toHaveCount(1);
      await note.click();
      const reader = page.locator("article").filter({ hasText: "System E2E Resident 获批记录" });
      await expect(reader).toContainText("Resident Hermes 在 Founder 选择‘仅这次’后，经认证 OC MCP 写入这条 Notebook 记录。");
      await expect(reader).toContainText(`receipt://resident/${approvalRunId}/approval_resident_1`);
      await expect(reader).toContainText("origin: \"assistant\"");
      await page.reload();
      await expect(page.locator("article").filter({ hasText: "System E2E Resident 获批记录" })).toContainText("经认证 OC MCP 写入这条 Notebook 记录");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C043", step: "approved-provider-write-visible-at-owner", visible: "Resident 获批后经 OC MCP 写入的 deposit 在 Notebook 所有人页面可搜索、读取并刷新恢复",
        authority: { provider: "Resident Hermes", capability: "notebook/capture", note_kind: "deposit", source_ref: `receipt://resident/${approvalRunId}/approval_resident_1`, transport: "authenticated MCP" },
        founder_review: "批准动作产生的业务结果是否出现在正确的所有人页面，并保留来源、Agent 与上下文信息",
      });
    });

    await test.step("C040 整页刷新后从 SessionDB 恢复会话历史", async () => {
      await page.goto(residentSessionUrl);
      await page.reload();
      const transcript = page.locator(".oc-m7-transcript");
      await expect(transcript.getByText("请演练一次需要 Founder 批准的 review，并保留收据", { exact: true })).toBeVisible();
      await expect(transcript.getByText("已完成本次 Founder review 演练，并保留可追溯收据。", { exact: true })).toBeVisible();
      // A preceding Journey may have created another valid Assistant session.
      // Recover the session selected by this Persona rather than assuming the
      // sidebar contains exactly one broadly named button.
      await expect(page.getByRole("button", { name: /Cockpit 助理/ })
        .filter({ hasText: residentSessionId.slice(-8) })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C040", step: "session-history-recovered", visible: "整页刷新后同一深链恢复用户消息、助理回复和会话索引",
        authority: { provider: "Resident Hermes", history_owner: "Hermes SessionDB", copied_to_oc_storage: false },
        founder_review: "离开再回来后，是否能从会话索引和历史准确继续之前的工作",
      });
    });

    await test.step("C042 澄清只响应当前运行的 pending interaction", async () => {
      await composer().fill("请发起一次需要我澄清 Project 的演练");
      await page.getByRole("button", { name: "发送" }).click();
      const clarification = page.getByRole("region", { name: "待澄清" });
      await expect(clarification).toContainText("这次复核应归入哪个 Project？");
      const clarified = page.waitForResponse((response) => response.request().method() === "POST"
        && /^\/api\/assistant\/runs\/run_resident_\d+\/clarification$/.test(new URL(response.url()).pathname));
      await clarification.getByRole("button", { name: "system-e2e" }).click();
      expect((await clarified).status()).toBe(200);
      await expect(page.getByText("已归入 system-e2e。", { exact: true }).last()).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C042", step: "clarification-bound-to-active-run", visible: "待澄清问题提供明确选项，回答后同一 run 继续并完成",
        authority: { run_id: new URL((await clarified).url()).pathname.split("/")[4], clarification_id: "clarification_resident_1", response: "system-e2e", status: "completed" },
        founder_review: "澄清问题是否带有足够上下文，回答后能否看出它继续的是同一轮任务",
      });
    });

    await test.step("C042 对运行中任务分别排队、插入并停止", async () => {
      await composer().fill("请开始一个用于控制测试的长任务");
      await page.getByRole("button", { name: "发送" }).click();
      await expect(page.getByText("RUNNING · 正在执行可控制的长任务", { exact: true })).toBeVisible();
      const modeSelect = page.getByLabel("补充方式");
      await modeSelect.selectOption("queue");
      await composer().fill("把这条排到下一步");
      const queued = page.waitForResponse((response) => response.request().method() === "POST"
        && /^\/api\/assistant\/runs\/run_resident_\d+\/messages$/.test(new URL(response.url()).pathname));
      await page.getByRole("button", { name: "排队" }).click();
      expect((await queued).status()).toBe(200);

      await modeSelect.selectOption("steer");
      await composer().fill("立即调整当前执行方向");
      const steered = page.waitForResponse((response) => response.request().method() === "POST"
        && /^\/api\/assistant\/runs\/run_resident_\d+\/messages$/.test(new URL(response.url()).pathname));
      await page.getByRole("button", { name: "插入" }).click();
      expect((await steered).status()).toBe(200);

      const stopped = page.waitForResponse((response) => response.request().method() === "POST"
        && /^\/api\/assistant\/runs\/run_resident_\d+\/stop$/.test(new URL(response.url()).pathname));
      await page.getByRole("button", { name: "停止" }).click();
      expect((await stopped).status()).toBe(200);
      await expect(page.getByText("cancelled", { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C042", step: "queue-steer-and-stop-bound-to-run", visible: "运行中可选择排到下一步或插入当前运行，停止后状态明确成为 cancelled",
        authority: { run_id: new URL((await stopped).url()).pathname.split("/")[4], controls: ["queue", "steer", "stop"], terminal_state: "cancelled" },
        founder_review: "排队、插入和停止的差异是否直观，停止后是否绝不会显示成成功完成",
      });
    });

    expect(transport.filter((item) => item.method === "POST" && item.path === "/api/assistant/turns" && item.status === 201)).toHaveLength(3);
    expect(transport.filter((item) => item.method === "GET" && item.path.endsWith("/events") && item.status === 200).length).toBeGreaterThanOrEqual(3);
    expect(transport.filter((item) => item.method === "POST" && item.path.endsWith("/approval") && item.status === 200)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "POST" && item.path.endsWith("/clarification") && item.status === 200)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "POST" && item.path.endsWith("/messages") && item.status === 200)).toHaveLength(2);
    expect(transport.filter((item) => item.method === "POST" && item.path.endsWith("/stop") && item.status === 200)).toHaveLength(1);
  } finally {
    await attachJourneyEvidence(testInfo, "J05", mode, timeline, transport);
  }
});
