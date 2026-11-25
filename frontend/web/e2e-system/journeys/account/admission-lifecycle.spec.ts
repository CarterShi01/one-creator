import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J01 Owner 完成统一身份、邮箱邀请与成员治理闭环", journey({
  id: "J01", area: "account", risk: "critical", cases: ["C001", "C002", "C003", "C004"], smoke: true,
}), async ({ page }, testInfo) => {
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await test.step("C001 已认证身份恢复原始深链", async () => {
      await enter(page, "/?v=system&system=members", "邀请成员");
      await expect(page.getByText("Google 或邮箱验证码")).toBeVisible();
      await expect(page.getByText("ContextOctopus 不保存密码")).toBeVisible();
      await expect(page.getByLabel("密码")).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C001", step: "identity-session-restored",
        visible: "统一身份会话进入成员治理深链，页面没有本地密码输入面",
        authority: { authentication: "workos", local_password: false },
        founder_review: "登录是否保持单一路径并恢复用户原本要去的位置",
      });
    });

    await test.step("C002 Owner 用邮箱预授权 Partner", async () => {
      await page.getByLabel("账号 ID").fill("e2e-partner");
      await page.getByLabel("登录邮箱").fill("e2e-partner@example.test");
      await page.getByLabel("显示名称").fill("System E2E Partner");
      const invited = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/account/accounts/identity-invite");
      await page.getByRole("button", { name: "授权邮箱" }).click();
      const response = await invited;
      expect(response.status()).toBe(201);
      const payload = await response.json() as Record<string, unknown>;
      expect(payload).not.toHaveProperty("code");
      expect(payload).not.toHaveProperty("password");
      await expect(page.getByRole("status").filter({ hasText: "e2e-partner 已等待登录" }))
        .toContainText("e2e-partner 已等待登录");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C002", step: "email-preauthorized",
        visible: "邀请只绑定邮箱与成员身份，不生成邀请码或本地密码",
        authority: { user_id: "e2e-partner", email: "e2e-partner@example.test", status: "invited" },
        founder_review: "邀请动作是否明确说明对方从统一登录入口进入",
      });
    });

    await test.step("C003 首次登录前也能收窄权限", async () => {
      const partnerRow = page.getByRole("row").filter({ hasText: "e2e-partner" });
      await expect(partnerRow).toContainText("等待首次登录");
      const informationPermission = partnerRow.getByRole("checkbox", { name: "System E2E Partner：信息交互" });
      await expect(informationPermission).toBeChecked();
      const narrowed = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/account/accounts/permissions");
      // Authorization revisions fence the live resource stream.  Wait for the
      // browser to re-read its own principal before starting another account
      // operation; a person naturally experiences the same brief re-check.
      const identityRefreshed = page.waitForResponse((response) => response.request().method() === "GET"
        && new URL(response.url()).pathname === "/v1/me");
      await informationPermission.click();
      expect((await narrowed).status()).toBe(200);
      expect((await identityRefreshed).status()).toBe(200);
      await expect(page.getByRole("heading", { name: "成员", exact: true })).toBeAttached();
      await expect(informationPermission).not.toBeChecked();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C003", step: "pending-member-permission-narrowed",
        visible: "邮箱待认领期间，成员权限仍由实例 Owner 管理",
        authority: { user_id: "e2e-partner", permission: "information.manage", enabled: false },
        founder_review: "身份认证和实例授权是否保持清楚分工",
      });
    });

    await test.step("C004 会话撤销能力仍保留", async () => {
      // The permission write can yield both an Account change and an
      // authorization-reset notice.  Re-enter after that security fence so
      // the confirmation dialog belongs to the current UI generation.
      await enter(page, "/?v=system&system=members", "邀请成员");
      const partnerRow = page.getByRole("row").filter({ hasText: "e2e-partner" });
      await partnerRow.getByRole("button", { name: "撤销 System E2E Partner 的所有会话" }).click();
      const confirmation = page.getByRole("alertdialog", { name: "确认撤销成员会话" });
      await expect(confirmation).toContainText("需要重新使用 Google 或邮箱验证码登录");
      const revoked = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/account/accounts/revoke-sessions");
      await confirmation.getByRole("button", { name: "确认撤销" }).click();
      const response = await revoked;
      expect(response.status()).toBe(200);
      const payload = await response.json() as {
        ok?: boolean;
        user?: { id?: string; session_epoch?: number };
        lifecycle_receipt?: {
          ok?: boolean;
          ref?: string;
          record?: { receipt_id?: string; target_refs?: string[]; evidence_refs?: string[] };
        };
      };
      expect(payload).toMatchObject({
        ok: true,
        user: { id: "e2e-partner" },
      });
      expect(payload.user?.session_epoch).toBeGreaterThan(1);
      if (payload.lifecycle_receipt) {
        expect(payload.lifecycle_receipt.ok).toBe(true);
        expect(payload.lifecycle_receipt.ref).toMatch(/^records:\/\/account:/);
        expect(payload.lifecycle_receipt.record?.receipt_id).toMatch(/^account:/);
        expect(payload.lifecycle_receipt.record?.target_refs).toContain("cockpit://account/e2e-partner");
        expect(payload.lifecycle_receipt.record?.evidence_refs).toContain(
          `oc-app://account-lifecycle/sessions-revoked/${payload.user?.session_epoch}`,
        );
      }
      // Revocation advances the authorization revision and deliberately
      // remounts the private workspace.  The response carries durable Account
      // authority; the success toast may disappear with the old generation.
      await expect(page.getByRole("heading", { name: "成员", exact: true })).toBeAttached();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C004", step: "member-sessions-revoked",
        visible: "切换认证体系后仍可独立撤销成员的实例会话",
        authority: { user_id: "e2e-partner", session_epoch: payload.user?.session_epoch, lifecycle_receipt: payload.lifecycle_receipt },
        founder_review: "邀请、权限和会话治理是否仍在同一个成员模型中闭环",
      });
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "POST", path: "/v1/account/accounts/identity-invite", status: 201 }),
      expect.objectContaining({ method: "POST", path: "/v1/account/accounts/permissions", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/account/accounts/revoke-sessions", status: 200 }),
    ]));
  } finally {
    await attachJourneyEvidence(testInfo, "J01", mode, timeline, transport);
  }
});
