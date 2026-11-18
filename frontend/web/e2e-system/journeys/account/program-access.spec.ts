import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J09 Persona 创建、清除一次性配置并撤销程序访问", journey({
  id: "J09", area: "account", risk: "critical", cases: ["C080", "C081", "C082", "C083"], smoke: true,
}), async ({ page }, testInfo) => {
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const label = mode === "full" ? `e2e-review-${Date.now().toString(36)}` : "e2e-review-contract";
  let oneTimeCommand = "";
  observeTransport(page, transport);

  try {
    await test.step("C080 只从程序访问页签发一次性配置", async () => {
      await enter(page, "/?v=onboarding&connection_view=programs", "程序访问");
      await page.getByRole("button", { name: "添加程序访问" }).click();
      await page.getByLabel("连接名称").fill(label);
      await page.getByLabel("客户端").selectOption("codex");
      const issued = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/account/hands");
      await page.getByRole("button", { name: "创建一次性配置" }).click();
      expect((await issued).status()).toBe(201);
      const oneTime = page.getByRole("alert").filter({ hasText: "一次性配置" });
      await expect(oneTime).toContainText(`${label} 的一次性配置`);
      oneTimeCommand = await oneTime.locator("code").innerText();
      expect(oneTimeCommand).toContain("OC_TOKEN=");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C080", step: "issued-without-secret-capture", visible: "页面仅此一次展示新程序配置（截图刻意禁用）",
        authority: { label, engine: "codex", revoked: false }, founder_review: "一次性与敏感性提示是否足够明确",
      }, { screenshot: false });
    });

    await test.step("C081 主动清除后刷新不能重新显示秘密", async () => {
      await page.getByRole("button", { name: "完成并清除" }).click();
      await expect(page.getByText(oneTimeCommand, { exact: true })).toHaveCount(0);
      const identityVerified = page.waitForResponse((response) => response.request().method() === "GET"
        && new URL(response.url()).pathname === "/v1/me");
      await page.reload();
      expect((await identityVerified).status()).toBe(200);
      await expect(page.getByText(oneTimeCommand, { exact: true })).toHaveCount(0);
      const row = page.getByRole("row").filter({ hasText: label });
      await expect(row).toContainText("Codex");
      await expect(row).toContainText("有效");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C081", step: "secret-cleared", visible: "刷新后只保留无秘密的凭据台账",
        authority: { label, ledger_visible: true, secret_visible: false }, founder_review: "清除后状态是否让人安心且不困惑",
      });
    });

    await test.step("C082 经确认撤销并在刷新后保持已撤销", async () => {
      const row = page.getByRole("row").filter({ hasText: label });
      await row.getByRole("button", { name: "撤销" }).click();
      const confirmation = page.getByRole("alertdialog", { name: "确认撤销程序访问" });
      await expect(confirmation).toContainText(`撤销「${label}」的程序访问？`);
      const revoked = page.waitForResponse((response) => response.request().method() === "DELETE"
        && new URL(response.url()).pathname === `/v1/account/hands/${label}`);
      await confirmation.getByRole("button", { name: "确认撤销" }).click();
      expect((await revoked).status()).toBe(200);
      await expect(row).toContainText("已撤销");
      await page.reload();
      await expect(page.getByRole("row").filter({ hasText: label })).toContainText("已撤销");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C082", step: "revoked-and-persisted", visible: "程序访问撤销后刷新仍为已撤销",
        authority: { label, revoked: true }, founder_review: "高影响撤销确认、结果与不可逆预期是否明确",
      });
    });

    let authorizationCode = "";
    await test.step("C083 Founder 在独立浏览器页核对机器与 Agent 后批准连接", async () => {
      await page.goto("/link?request=TEST-2345");
      await expect(page.getByRole("heading", { name: "允许连接这台机器？" })).toBeVisible();
      await expect(page.getByText("System E2E workstation", { exact: true })).toBeVisible();
      await expect(page.getByText("Codex", { exact: true })).toBeVisible();
      await expect(page.getByText("其他 Agent、项目和已有对话不会被接管", { exact: false })).toBeVisible();
      const approved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/account/device-authorizations/TEST-2345");
      await page.getByRole("button", { name: "允许连接" }).click();
      const response = await approved;
      expect(response.status()).toBe(200);
      const payload = await response.json() as { authorization_code?: string; state?: string; machine_ref?: string; agent?: string };
      authorizationCode = String(payload.authorization_code ?? "");
      expect(authorizationCode).toMatch(/^[A-Z2-9]{4}(?:-[A-Z2-9]{4}){2}$/);
      expect(payload).toMatchObject({ state: "approved", machine_ref: "machine://system-e2e", agent: "codex" });
      await expect(page.getByRole("heading", { name: "复制一次性验证码" })).toBeVisible();
      await expect(page.getByText(authorizationCode, { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C083", step: "device-approved-without-secret-capture", visible: "核对机器与 Agent 后仅此一次显示粘贴回 Agent 的授权码（截图刻意禁用）",
        authority: { user_code: "TEST-2345", machine_ref: "machine://system-e2e", agent: "codex", state: "approved" }, founder_review: "授权对象、范围和一次性验证码说明是否足以避免误授权",
      }, { screenshot: false });
    });

    await test.step("C083 刷新不会重放一次性授权码", async () => {
      await page.reload();
      await expect(page.getByText(authorizationCode, { exact: true })).toHaveCount(0);
      await expect(page.getByRole("button", { name: "重新生成验证码" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C083", step: "authorization-code-not-replayed", visible: "刷新后一次性授权码消失，只能显式重新生成",
        authority: { state: "approved", authorization_code_visible: false, final_machine_credential_visible: false }, founder_review: "验证码消失后的恢复操作是否明确，又不会诱导用户反复生成",
      });
    });

    expect(transport).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "POST", path: "/v1/account/hands", status: 201 }),
      expect.objectContaining({ method: "DELETE", path: `/v1/account/hands/${label}`, status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/account/device-authorizations/TEST-2345", status: 200 }),
    ]));
  } finally {
    await attachJourneyEvidence(testInfo, "J09", mode, timeline, transport);
  }
});
