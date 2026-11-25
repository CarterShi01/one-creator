import { expect, test } from "@playwright/test";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "../../web/ui-contract/fixtures";

test("back and forward restore the selected message, actual scroll and focus without a new document", async ({ page }) => {
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page); await mockM6KnowledgeSystemApi(page);
  const messages = Array.from({ length: 80 }, (_, index) => {
    const identity = `msg_${index.toString(16).padStart(24, "0")}`;
    return { schema: "oc.message-view/1", disposition: null, effective_disposition: "unread", observed_at: "2026-09-01T21:00:00Z",
      message: { schema: "oc.message/1", message_id: identity, ref: `message://${identity}`, recipient_ref: "principal://e2e",
        producer_id: "operations.health", source_event_key: `history-${index}`, message_type: "operations.component.red",
        kind: "action_required", priority: "high", summary: `历史位置验收 ${index}`, instruction: "核对资料。",
        subject_refs: [], evidence_refs: [], completion_policy: "source", state: "open", occurred_at: "2026-09-01T20:30:00Z",
        received_at: "2026-09-01T20:30:01Z", resolved_at: null, withdrawn_at: null, withdraw_reason: null,
        revision: 1, payload_digest: "a".repeat(64) } };
  });
  const hub = messages.map((view) => ({ ...view, type: { id: "alert", name: "系统告警", handling: "tell" },
    module: "system", waiting_on: "you", unseen: false, decision: null }));
  await page.route("**/v1/automation/messages?*", (route) => route.fulfill({ json: {
    ok: true, schema: "oc.automation-messages/1", messages: hub, count: hub.length, truncated: false, observed_at: "2026-09-01T21:00:00Z",
  } }));
  await page.route("**/v1/automation/message?*", (route) => {
    const ref = new URL(route.request().url()).searchParams.get("message_ref");
    return route.fulfill({ json: { ok: true, ...hub.find((item) => item.message.ref === ref), decisions: [] } });
  });
  await page.goto("/cockpit?v=automation&automation_view=messages");
  const rows = page.locator(".oc-m6-attention-list > .oc-message-item > .oc-message-row");
  await expect(rows).toHaveCount(80);
  const documentId = await page.evaluate(() => {
    document.documentElement.dataset.journey = crypto.randomUUID();
    return document.documentElement.dataset.journey;
  });
  await rows.filter({ hasText: "历史位置验收 30" }).click();
  await expect(page).toHaveURL(/msg=msg_/);
  const selectedHref = new URL(page.url()).search;
  const scroll = page.locator(".oc-desktop-workspace__canvas");
  await scroll.evaluate((element) => { element.scrollTop = 500; });
  await page.locator("#hub-messages-title").focus();
  await expect.poll(() => scroll.evaluate((element) => element.scrollTop)).toBe(500);
  await page.getByRole("navigation", { name: "业务导航" }).getByRole("link", { name: "Agent", exact: true }).click();
  await expect(page).toHaveURL(/v=agent/);
  await page.goBack();
  await expect.poll(() => new URL(page.url()).search).toBe(selectedHref);
  await expect(rows.filter({ hasText: "历史位置验收 30" })).toHaveAttribute("aria-current", "true");
  await expect.poll(() => scroll.evaluate((element) => element.scrollTop)).toBe(500);
  await expect(page.locator("#hub-messages-title")).toBeFocused();
  await page.goForward();
  await expect(page).toHaveURL(/v=agent/);
  await expect.poll(() => page.evaluate(() => document.documentElement.dataset.journey)).toBe(documentId);
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("dialog", { name: "前往工作面" }).getByText("最近访问", { exact: true }).first()).toBeVisible();
});
