import { expect, test, type Page } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { mode, persona } from "../../support/persona";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

async function enterMobile(page: Page): Promise<void> {
  await page.goto("/m", { waitUntil: "domcontentloaded" });
  await expect(page.getByLabel("账号 ID")).toBeVisible();
  await page.getByLabel("账号 ID").fill(persona.user);
  await page.getByLabel("密码").fill(persona.password);
  await page.getByRole("button", { name: "进入 Cockpit" }).click();
  await expect(page.getByRole("navigation", { name: "Mobile Next 导航" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "消息" })).toBeVisible();
}

async function sendAndStop(page: Page, message: string): Promise<{ context_ref?: string; run_id?: string }> {
  const composer = page.getByLabel("发送给 Resident Hermes");
  await composer.fill(message);
  const started = page.waitForResponse((response) => response.request().method() === "POST"
    && new URL(response.url()).pathname === "/api/assistant/turns");
  await page.getByRole("button", { name: "发送" }).click();
  const response = await started;
  expect(response.status()).toBe(201);
  const request = response.request().postDataJSON() as { context_ref?: string };
  const payload = await response.json() as { run_id?: string };
  await expect(page.getByRole("button", { name: "停止" })).toBeVisible();
  const stopped = page.waitForResponse((candidate) => candidate.request().method() === "POST"
    && new URL(candidate.url()).pathname === `/api/assistant/runs/${payload.run_id}/stop`);
  await page.getByRole("button", { name: "停止" }).click();
  expect((await stopped).status()).toBe(200);
  await expect(page.getByText("停止请求已送达，正在等待运行结束。", { exact: true })).toBeVisible();
  return { context_ref: request.context_ref, run_id: payload.run_id };
}

test("J14 Founder 在手机消息、聊天与共享 Session 间保持同一控制上下文", journey({
  id: "J14", area: "mobile", risk: "critical", cases: ["C130", "C131", "C132", "C133"],
}), async ({ page }, testInfo) => {
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await test.step("C130 手机准入后只出现三个当前指令入口", async () => {
      await enterMobile(page);
      const navigation = page.getByRole("navigation", { name: "Mobile Next 导航" });
      await expect(navigation.getByRole("link")).toHaveText(["收件消息", "Hermes聊天", "Root进行中"]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C130", step: "mobile-current-shell-admitted",
        visible: "390px 手机入口完成真实登录，只呈现消息、聊天和进行中三个现役指令面且无横向溢出。",
        authority: { principal: persona.user, routes: ["/m", "/m/chat", "/m/work"], viewport: "390x844" },
        founder_review: "首次打开时身份、三个入口和当前所在位置是否一眼可懂，是否像手机产品而非缩窄的桌面页。",
      });
    });

    await test.step("C131 Message 上下文经刷新后仍原样交给 Resident", async () => {
      const card = page.locator(".oc-mobile-next__message-list article").filter({ hasText: "系统 E2E：确认健康收据的异常状态" });
      await expect(card).toBeVisible();
      await card.getByRole("button", { name: "去聊天" }).click();
      await expect(page).toHaveURL(/\/m\/chat$/);
      await expect(page.getByText("当前现场", { exact: true })).toBeVisible();
      await expect(page.getByText("系统 E2E：确认健康收据的异常状态", { exact: true })).toBeVisible();
      await page.reload();
      await expect(page.getByText("系统 E2E：确认健康收据的异常状态", { exact: true })).toBeVisible();
      const turn = await sendAndStop(page, "请基于当前消息控制后续处理；先只报告状态，不执行写入。");
      expect(turn.context_ref).toMatch(/^message:\/\/msg_[0-9a-f]{24}$/);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C131", step: "message-context-survives-and-reaches-resident",
        visible: "从消息进入聊天后，当前现场跨刷新保留；文字指令携带同一个不透明 Message ref 到 Resident，并可停止。",
        authority: { context_ref: turn.context_ref, conversation_owner: "Resident Hermes", command: "stop" },
        founder_review: "从待处理消息转入对话时，是否明确知道正在谈哪件事，刷新或停止后是否仍可信。",
      });
    });

    await test.step("C132 手机创建 PC 共用的 Project Session 并继续控制", async () => {
      await page.getByRole("navigation", { name: "Mobile Next 导航" }).getByRole("link", { name: /进行中/ }).click();
      await expect(page).toHaveURL(/\/m\/work$/);
      const launcher = page.getByRole("region", { name: "共享 Codex 工作现场" });
      await expect(launcher.getByRole("heading", { name: "Codex 工作现场" })).toBeVisible();
      await launcher.getByRole("button", { name: "＋ 新建" }).click();
      await expect(launcher.getByLabel("Project")).toHaveValue(persona.project);
      await expect(launcher.getByLabel("Workspace")).not.toHaveValue("");
      await expect(launcher.getByLabel("Agent")).not.toHaveValue("");
      const created = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/runtime/project-sessions");
      await launcher.getByRole("button", { name: "创建并去对话" }).click();
      const response = await created;
      expect(response.status()).toBe(201);
      const request = response.request().postDataJSON() as Record<string, unknown>;
      expect(request).toMatchObject({ project: persona.project });
      expect(request).not.toHaveProperty("task_id");
      const receipt = await response.json() as { site_ref: string; context: { project: string; workspace_ref: string; machine_ref: string; agent_ref: string } };
      expect(receipt.site_ref).toMatch(/^session:\/\/omnigent\//);
      await expect(page).toHaveURL(/\/m\/chat$/);
      await expect(page.getByText(receipt.context.project, { exact: false })).toBeVisible();
      await page.reload();
      await expect(page.getByText(receipt.context.project, { exact: false })).toBeVisible();
      const turn = await sendAndStop(page, "请控制这个共享工作现场并报告当前状态；不要修改文件。");
      expect(turn.context_ref).toBe(receipt.site_ref);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C132", step: "shared-project-session-created-and-controlled",
        visible: "手机选择 Project、Workspace 和 Agent 后创建真实 Omnigent Project Session；当前现场跨刷新保留并原样进入 Resident 控制请求。",
        authority: { site_ref: receipt.site_ref, ...receipt.context, task_created: false },
        founder_review: "手机新建工作现场时落点是否足以避免选错；创建后去对话、刷新和停止是否是一条连续路径。",
      });
    });

    await test.step("C133 语音不可用时诚实关闭，文字控制不受阻", async () => {
      const voice = page.getByRole("button", { name: "按住说话" });
      await expect(voice).toBeDisabled();
      const composer = page.getByLabel("发送给 Resident Hermes");
      const textAction = page.getByRole("button", { name: /^(发送|补充)$/ });
      await expect(composer).toBeEnabled();
      await composer.fill("文字控制仍可使用");
      await expect(textAction).toBeEnabled();
      await composer.fill("");
      await expect(textAction).toBeDisabled();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C133", step: "speech-unavailable-fails-closed",
        visible: "隔离环境未配置语音 Provider 时，按住说话明确不可操作；同一页面的文字指令仍可使用。",
        authority: { capability: "/api/speech/capabilities", speech_available: false, text_control_verified: true },
        founder_review: "语音不可用时是否不会诱导点击或假装录音；文字替代路径是否仍然自然。",
      });
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "GET", path: "/api/messages", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/api/runtime-center", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/api/runtime/project-sessions", status: 201 }),
      expect.objectContaining({ method: "POST", path: "/api/assistant/turns", status: 201 }),
      expect.objectContaining({ method: "GET", path: "/api/speech/capabilities", status: 200 }),
    ]));
  } finally {
    await attachJourneyEvidence(testInfo, "J14", mode, timeline, transport);
  }
});
