import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { mode, persona } from "../../support/persona";

test("J01 Founder 完成登录、邀请、激活与实时权限闭环", journey({
  id: "J01", area: "account", risk: "critical", cases: ["C001", "C002", "C003", "C004"], smoke: true,
}), async ({ page, browser }, testInfo) => {
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await test.step("C001 错误凭据不会建立假会话", async () => {
      await page.goto(`/?v=map&kind=projects&obj=${encodeURIComponent(`project:${persona.project}`)}&ptab=work`);
      await page.getByLabel("账号 ID").fill(persona.user);
      await page.getByLabel("密码").fill("deliberately-wrong-fixture-password");
      const rejected = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/login");
      await page.getByRole("button", { name: "进入 Cockpit" }).click();
      expect((await rejected).status()).toBe(401);
      await expect(page.getByRole("alert")).toHaveText("账号 ID 或密码不正确。");
      await expect(page.getByLabel("密码")).toHaveValue("");
      await checkpoint(page, testInfo, timeline, { case_id: "C001", step: "credentials-rejected", visible: "错误凭据被 Account 明确拒绝，页面仍在准入门", authority: { session_created: false, status: 401 }, founder_review: "错误提示是否明确，又不会泄露账号是否存在" });
    });

    await test.step("C002 正确凭据恢复原始深链", async () => {
      await page.getByLabel("密码").fill(persona.password);
      const accepted = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/login");
      await page.getByRole("button", { name: "进入 Cockpit" }).click();
      expect((await accepted).status()).toBe(200);
      await expect(page.getByRole("navigation", { name: "工作视图" })).toBeVisible();
      expect(new URL(page.url()).searchParams.get("obj")).toBe(`project:${persona.project}`);
      expect(new URL(page.url()).searchParams.get("ptab")).toBe("work");
      await checkpoint(page, testInfo, timeline, { case_id: "C002", step: "deep-link-restored", visible: "正确凭据进入 Cockpit 并恢复原任务深链", authority: { principal: persona.user, project: persona.project }, founder_review: "登录是否保留用户原本要去的位置，而不是把人丢回首页" });
    });

    await test.step("C003 退出立即失效且刷新不能复活旧会话", async () => {
      const loggedOut = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/logout");
      await page.getByRole("button", { name: "退出", exact: true }).click();
      expect((await loggedOut).status()).toBe(200);
      await expect(page.getByLabel("账号 ID")).toBeVisible();
      await page.reload();
      await expect(page.getByLabel("账号 ID")).toBeVisible();
      await checkpoint(page, testInfo, timeline, { case_id: "C003", step: "logout-persisted", visible: "退出后的服务端会话失效，刷新仍停留在准入门", authority: { session_valid: false }, founder_review: "退出反馈与刷新后的安全状态是否符合预期" });
    });

    await test.step("C003 同一 Persona 可以重新登录", async () => {
      await page.getByLabel("账号 ID").fill(persona.user);
      await page.getByLabel("密码").fill(persona.password);
      await page.getByRole("button", { name: "进入 Cockpit" }).click();
      await expect(page.getByRole("navigation", { name: "工作视图" })).toBeVisible();
    });

    let partnerContext: Awaited<ReturnType<typeof browser.newContext>> | null = null;
    await test.step("C004 Founder 邀请 Partner，并在激活前收窄助理权限", async () => {
      await page.goto("/?v=onboarding&connection_view=members");
      await expect(page.getByRole("heading", { level: 1, name: "成员与权限" })).toBeVisible();
      await page.getByLabel("账号 ID").fill("e2e-partner");
      await page.getByLabel("显示名称").fill("System E2E Partner");
      const invited = page.waitForResponse((response) => response.request().method() === "POST" && new URL(response.url()).pathname === "/api/members/invite");
      await page.getByRole("button", { name: "生成一次性邀请码" }).click();
      const inviteResponse = await invited;
      expect(inviteResponse.status()).toBe(201);
      const invitePayload = await inviteResponse.json() as { code?: string; user?: { status?: string } };
      const inviteCode = String(invitePayload.code ?? "");
      expect(inviteCode.length).toBeGreaterThan(20);
      expect(invitePayload.user?.status).toBe("invited");
      const oneTime = page.getByRole("status").filter({ hasText: "e2e-partner 的邀请码" });
      await expect(oneTime.locator("code")).toHaveText(inviteCode);

      const partnerRow = page.getByRole("row").filter({ hasText: "e2e-partner" });
      await expect(partnerRow).toContainText("待激活");
      const assistantPermission = partnerRow.getByRole("checkbox", { name: "System E2E Partner：助理" });
      await expect(assistantPermission).toBeChecked();
      const narrowed = page.waitForResponse((response) => response.request().method() === "POST" && new URL(response.url()).pathname === "/api/members/permissions");
      await assistantPermission.click();
      expect((await narrowed).status()).toBe(200);
      await expect(assistantPermission).toBeChecked({ checked: false });
      await checkpoint(page, testInfo, timeline, { case_id: "C004", step: "invite-issued-and-permission-narrowed", visible: "一次性邀请码只在 Founder 页出现；待激活 Partner 的助理能力已关闭", authority: { user_id: "e2e-partner", status: "invited", permission: "assistant.use", enabled: false }, founder_review: "邀请秘密的一次性边界、成员状态和权限矩阵是否容易理解" }, { screenshot: false });

      partnerContext = await browser.newContext({ baseURL: new URL(page.url()).origin });
      const partner = await partnerContext.newPage();
      const partnerTransport: TransportEntry[] = [];
      observeTransport(partner, partnerTransport);
      await partner.goto(`/app#invite=${encodeURIComponent(inviteCode)}`);
      await expect(partner.getByText("使用一次性邀请码建立你的账号密码。")).toBeVisible();
      await partner.getByLabel("设置密码").fill("local-partner-fixture-password");
      await partner.getByLabel("再次输入").fill("local-partner-fixture-password");
      const activated = partner.waitForResponse((response) => new URL(response.url()).pathname === "/api/activate");
      await partner.getByRole("button", { name: "激活并进入" }).click();
      expect((await activated).status()).toBe(200);
      await expect(partner.getByRole("navigation", { name: "业务导航" })).toBeVisible();
      await partner.goto("/?v=chat");
      await expect(partner.getByRole("heading", { level: 1, name: "Resident Hermes" })).toBeVisible();
      await expect(partner.getByRole("alert")).toContainText("会话索引暂不可达");

      await page.reload();
      const activePartnerRow = page.getByRole("row").filter({ hasText: "e2e-partner" });
      await expect(activePartnerRow).toContainText("使用中");
      const restoredPermission = activePartnerRow.getByRole("checkbox", { name: "System E2E Partner：助理" });
      const restored = page.waitForResponse((response) => response.request().method() === "POST" && new URL(response.url()).pathname === "/api/members/permissions");
      await restoredPermission.click();
      expect((await restored).status()).toBe(200);
      await expect(restoredPermission).toBeChecked();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C004", step: "member-active-and-permission-restored", visible: "Founder 成员表显示 Partner 已激活，助理权限恢复为开启；一次性邀请码已不再呈现",
        authority: { user_id: "e2e-partner", status: "active", assistant_use: true, invite_secret_visible: false }, founder_review: "成员身份、当前状态和权限开关是否能在同一工作面快速核对",
      });

      await partner.reload();
      await expect(partner.getByRole("button", { name: "＋ 新会话" })).toBeVisible();
      await expect(partner.getByText("会话索引暂不可达")).toHaveCount(0);
      await checkpoint(partner, testInfo, timeline, { case_id: "C004", step: "activation-and-live-permission-restored", visible: "Partner 在独立浏览器激活后先被拒绝使用助理；Founder 恢复权限后无需重新登录即可进入", authority: { user_id: "e2e-partner", status: "active", permission_revision: "incremented twice", assistant_use: true }, founder_review: "被邀请者的激活体验、权限拒绝和 Founder 恢复后的即时生效是否符合团队协作预期" });
      transport.push(...partnerTransport);
    });
    await partnerContext?.close();

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "POST", path: "/api/login", status: 401 }),
      expect.objectContaining({ method: "POST", path: "/api/login", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/api/logout", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/api/members/invite", status: 201 }),
      expect.objectContaining({ method: "POST", path: "/api/activate", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/api/assistant/sessions", status: 403 }),
    ]));
    expect(transport.filter((item) => item.method === "POST" && item.path === "/api/members/permissions" && item.status === 200)).toHaveLength(2);
  } finally {
    await attachJourneyEvidence(testInfo, "J01", mode, timeline, transport);
  }
});
