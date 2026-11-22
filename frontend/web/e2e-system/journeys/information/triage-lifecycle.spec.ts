import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J06 Founder 复核 Information owner、未接入处理器与项目页里的知识沉淀", journey({
  id: "J06", area: "information", risk: "high", cases: ["C050", "C051", "C053", "C055"], smoke: true,
}), async ({ page }, testInfo) => {
  test.setTimeout(600_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const summary = "系统 E2E：确认健康收据的异常状态";
  let informationEventId = "";
  observeTransport(page, transport);
  try {
    await test.step("C051 未接入外部处理器时保留 Information 权威事件", async () => {
      const eventTitle = "系统 E2E：请 Officer 核验这条外部请求";
      // The 信息集成 page left the product (round two); its old link lands on 系统 › 诊断 › 健康.
      await enter(page, "/?v=onboarding&system=integrations", /.+/);
      await expect(page).toHaveURL(/[?&]v=system&system=health(&|$)/);

      const response = await page.context().request.get("/v1/information/events?limit=100");
      expect(response.ok()).toBeTruthy();
      const payload = await response.json() as { owner: string; processor: { status: string }; events: { event_id: string; payload: { text?: string } }[] };
      expect(payload.owner).toBe("information");
      expect(payload.processor.status).toBe("unavailable");
      informationEventId = payload.events.find((event) => event.payload.text === eventTitle)?.event_id ?? "";
      expect(informationEventId).toMatch(/^info_/);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C051", step: "information-owner-without-processor", visible: "旧的信息集成地址落到系统诊断；没有接入处理器时 Information Authority 仍保留原始事件。",
        authority: { event_id: informationEventId, owner: payload.owner, processor_status: payload.processor.status }, founder_review: "权威事件与外部执行者是否明确分离",
      });
    });

    await test.step("C055 刷新保留原始事件且不伪造送达", async () => {
      await page.reload();
      await expect(page).toHaveURL(/[?&]v=system&system=health(&|$)/);
      const response = await page.context().request.get("/v1/information/events?limit=100");
      expect(response.ok()).toBeTruthy();
      const payload = await response.json() as { events: { event_id: string; stage: string; delivery?: unknown }[] };
      const event = payload.events.find((candidate) => candidate.event_id === informationEventId);
      expect(event).toMatchObject({ event_id: informationEventId, stage: "received" });
      expect(event).not.toHaveProperty("delivery");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C055", step: "unprocessed-event-survives-refresh", visible: "刷新后原始事件仍停在 received，没有虚构运行或送达回执。",
        authority: { event_id: informationEventId, owner: "information", delivery_claimed: false },
        founder_review: "未接入状态是否不会被展示为已执行成功",
      });
    });

    await test.step("C050 选择业务消息并记录个人已读状态", async () => {
      await enter(page, "/?v=automation&automation_view=messages&f=all", "消息");
      await page.getByRole("button", { name: new RegExp(summary) }).click();
      await expect(page.getByRole("heading", { name: summary })).toBeVisible();
      const marked = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/messages/msg_ec65b278915b2f4aa491222f/read");
      await page.getByRole("button", { name: "标记已读" }).click();
      expect((await marked).status()).toBe(200);
      await expect(page.getByRole("button", { name: "标记已读" })).toHaveCount(0);
      await page.reload();
      await expect(page.getByRole("heading", { name: summary })).toBeVisible();
      await expect(page.getByRole("button", { name: "标记已读" })).toHaveCount(0);
      const persisted = await page.context().request.get("/v1/messages/msg_ec65b278915b2f4aa491222f");
      expect(persisted.ok()).toBeTruthy();
      expect(await persisted.json()).toMatchObject({ effective_disposition: "read", message: { state: "open" } });
      await checkpoint(page, testInfo, timeline, {
        case_id: "C050", step: "message-read-persisted", visible: "自动化 › 消息记录个人已读；刷新后已读操作不再出现，需源端解决的 Message 仍保持开放。",
        authority: { disposition: "read", message_state: "open", owner: "Message" }, founder_review: "已读与源端解决的区别是否足够明确",
      });
    });

    await test.step("C053 Founder 在项目页的 Review 里审阅知识候选并批准沉淀", async () => {
      const promotionId = "kpr_00000000000000000000000000000053";
      // One project page since round one: pending promotions wait in its Review rail.
      await enter(page, "/?v=projects&obj=project%3Asystem-e2e", "系统端到端验证");
      const card = page.locator('.oc-resource-review[data-kind="promotion"]').filter({ hasText: "system-e2e 有一条 Task 知识等待确认" });
      await expect(card).toBeVisible();
      await card.getByRole("button", { name: "看改动" }).click();
      await expect(card.locator(".oc-resource-review__body")).toContainText("项目研究结论必须引用一手来源");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C053", step: "promotion-evidence-reviewed", visible: "项目页右侧 Review 的「沉淀」卡片展开后显示要写入的正文",
        authority: { promotion_id: promotionId, state: "pending", task_id: "9001", target_location: "project-resource" }, founder_review: "批准前的正文是否足以判断这条知识值得长期保留",
      });

      const approved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/project-knowledge/decision");
      await card.getByRole("button", { name: "Accept" }).click();
      const response = await approved;
      expect(response.status()).toBe(200);
      expect(response.request().postDataJSON()).toMatchObject({ promotion_id: promotionId, decision: "approve" });
      const payload = await response.json() as { promotion?: { state?: string; revision?: number; receipt?: { location?: string } } };
      expect(payload.promotion).toMatchObject({ state: "applied", revision: 2, receipt: { location: "project-resource" } });
      await expect(card).toHaveCount(0);

      await page.locator('.oc-project-pages [data-resource-path="product"]').click();
      await page.locator('.oc-project-pages [data-resource-path="product/source-policy.md"]').click();
      const documentBody = page.locator("article.oc-project-document");
      await expect(documentBody).toContainText("OC provenance");
      await expect(documentBody).toContainText(`Promotion: project-knowledge://${promotionId}`);
      await page.reload();
      await expect(documentBody).toContainText("项目研究结论必须引用一手来源");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C053", step: "promotion-applied-and-readable", visible: "批准后项目「产品」目录里出现文档，正文保留 Promotion、Task 与 findings 溯源，刷新后仍存在",
        authority: { promotion_id: promotionId, state: "applied", target_ref: "project://system-e2e/context/product/source-policy.md" }, founder_review: "沉淀后的文档是否出现在预期项目位置，溯源信息是否够用但不过度干扰阅读",
      });
    });

    expect(transport.filter((item) => item.method === "POST"
      && item.path === "/v1/messages/msg_ec65b278915b2f4aa491222f/read" && item.status === 200)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "POST" && item.path === "/v1/information/process")).toHaveLength(0);
    // The two direct Authority reads above are asserted from their responses;
    // Playwright's page transport observer intentionally does not see APIRequestContext calls.
    // The promotion id now travels in the request body (checked on the response wait above).
    expect(transport.filter((item) => item.method === "POST"
      && item.path === "/v1/project-knowledge/decision" && item.status === 200)).toHaveLength(1);
  } finally {
    await attachJourneyEvidence(testInfo, "J06", mode, timeline, transport);
  }
});
