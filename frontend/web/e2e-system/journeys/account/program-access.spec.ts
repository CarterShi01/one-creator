import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, privateWebHref } from "../../support/persona";

// 程序访问 left the product in round two (08-C6): Agents connect through MCP +
// OAuth, and what may act as the person is the 已允许 list on Agent › 接入新 Agent.
// An older program key still exists for the optional CLI; it is issued through
// the API here (as that CLI does) and revoked from 已允许.
test("J09 已允许列表显示程序钥匙但不显示秘密，撤销立即生效，并批准一台机器的连接", journey({
  id: "J09", area: "account", risk: "critical", cases: ["C080", "C081", "C082", "C083"], smoke: true,
}), async ({ page }, testInfo) => {
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const label = mode === "full" ? `e2e-review-${Date.now().toString(36)}` : "e2e-review-contract";
  let secret = "";
  observeTransport(page, transport);
  const allowed = () => page.getByRole("region", { name: "已允许" });
  const row = () => allowed().getByRole("listitem").filter({ hasText: label });
  const openAllowed = async () => {
    if (!await allowed().isVisible().catch(() => false)) {
      await page.getByText("已允许的访问").click();
    }
    await expect(allowed()).toBeVisible();
  };

  try {
    await test.step("C080 旧的程序访问地址落到「接入新 Agent」，接入只给 MCP 说明", async () => {
      await enter(page, "/?v=onboarding&connection_view=programs", "接入 Agent");
      await expect(page).toHaveURL(/[?&]v=agent&agent_view=connect(&|$)/);
      const connect = page.getByRole("article", { name: "接入 Agent" });
      await expect(connect).toContainText("复制到 Agent");
      await expect(connect).toContainText("在浏览器确认");
      await expect(connect).toContainText("通用一句话");
      await expect(page.getByRole("button", { name: "添加程序访问" })).toHaveCount(0);
      await openAllowed();
      const issued = await page.request.post("/v1/account/hands", {
        data: { label, engine: "codex" },
        // OC App rejects cookie-authenticated writes without a same-origin proof.
        headers: { origin: new URL(page.url()).origin },
      });
      expect(issued.status()).toBe(201);
      secret = String((await issued.json() as { token?: string }).token ?? "");
      expect(secret).toMatch(/^oc_hand_/);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C080", step: "program-access-retired", visible: "旧地址打开「接入新 Agent」：只有 MCP 接入说明和「已允许」，页面不再签发程序钥匙",
        authority: { label, engine: "codex", issued_by: "API (optional CLI path)" }, founder_review: "接入入口是否只剩一条清楚的路",
      }, { screenshot: false });
    });

    await test.step("C081 程序钥匙出现在已允许里，刷新后也不显示秘密", async () => {
      await page.reload();
      await openAllowed();
      await expect(row()).toContainText("旧的程序访问");
      await expect(page.getByText(secret, { exact: false })).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C081", step: "key-listed-without-secret", visible: "已允许列出这把程序钥匙、允许时间与最近使用，不显示任何秘密",
        authority: { label, ledger_visible: true, secret_visible: false }, founder_review: "列表是否让人一眼看清谁能代表自己使用 OC",
      });
    });

    await test.step("C082 两步撤销，刷新后不再出现在已允许", async () => {
      await row().getByRole("button", { name: "撤销" }).click();
      const revoked = page.waitForResponse((response) => response.request().method() === "DELETE"
        && new URL(response.url()).pathname === `/v1/account/credentials/hand/${label}`);
      await row().getByRole("button", { name: "确认撤销" }).click();
      expect((await revoked).status()).toBe(200);
      await expect(allowed().getByRole("status")).toContainText(`已撤销「${label}」，立即生效。`);
      await expect(row()).toHaveCount(0);
      await page.reload();
      await openAllowed();
      await expect(row()).toHaveCount(0);
      const ledger = await page.request.get("/v1/account/hands");
      expect(ledger.ok()).toBeTruthy();
      const hands = (await ledger.json() as { hands: Array<{ label: string; revoked?: boolean }> }).hands;
      expect(hands.find((item) => item.label === label)).toMatchObject({ revoked: true });
      await checkpoint(page, testInfo, timeline, {
        case_id: "C082", step: "revoked-and-persisted", visible: "撤销要再点一次确认；之后它从已允许消失，刷新后仍不在，台账保留已撤销记录",
        authority: { label, revoked: true }, founder_review: "撤销确认、结果与立即生效的说明是否明确",
      });
    });

    let authorizationCode = "";
    await test.step("C083 Founder 在独立浏览器页核对机器与 Agent 后批准连接", async () => {
      await page.goto(privateWebHref("/link?request=TEST-2345"));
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
      expect.objectContaining({ method: "DELETE", path: `/v1/account/credentials/hand/${label}`, status: 200 }),
      expect.objectContaining({ method: "POST", path: "/v1/account/device-authorizations/TEST-2345", status: 200 }),
    ]));
  } finally {
    await attachJourneyEvidence(testInfo, "J09", mode, timeline, transport);
  }
});
