import { expect, test, type Page } from "@playwright/test";
import type { Message } from "@oc/contract/message";
import { messageTaskLink } from "../../workspace/src/query/message-navigation";
import { mockM5Api, mockM6TodayApi, mockM9AgentApi, mockProbeApi, quietAttentionFixture } from "./fixtures";

const message: Message = {
  schema: "oc.message/1", message_id: "msg_lease_wait", ref: "message://msg_lease_wait",
  recipient_ref: "principal://e2e", producer_id: "work.dispatch", source_event_key: "waiting:lease-305:q-305",
  message_type: "work.lease.waiting", kind: "action_required", priority: "urgent",
  summary: "Task #305 的 Claude Code 正在等你回答", instruction: "打开 Task 回答 Agent 的问题。",
  subject_refs: ["project://algorithm_practice", "work://task/305", "task://lease/lease-305"],
  evidence_refs: ["task://lease/lease-305"], completion_policy: "source", state: "open",
  occurred_at: "2026-10-28T00:00:00Z", received_at: "2026-10-28T00:00:01Z",
  resolved_at: null, withdrawn_at: null, withdraw_reason: null, revision: 1, payload_digest: "a".repeat(64),
};

test("waiting-lease navigation rejects ambiguous, malformed and unrelated messages", () => {
  const task = "work://task/305";
  for (const changes of [
    { producer_id: "untrusted" }, { producer_id: "project.knowledge-promotion" }, { message_type: "operations.component.red" },
    { subject_refs: ["project://algorithm_practice"] },
    { subject_refs: [task, "work://task/1"] },
    { subject_refs: ["work://task/305?next=https://evil.test"] },
    { subject_refs: ["work://task/../305"] },
    // The retired project-scoped identity is not parsed any more (ADR 0156).
    { subject_refs: ["kanban://algorithm_practice/_work/305"] },
  ]) expect(messageTaskLink({ ...message, ...changes } as Message)).toBeNull();
  expect(messageTaskLink({ ...message, subject_refs: [...message.subject_refs, ...message.subject_refs] })).toEqual(messageTaskLink(message));
  expect(messageTaskLink(message)?.href).toBe("/cockpit?v=work&task=305");
  expect(messageTaskLink({ ...message, state: "resolved" })?.label).toBe("查看 Task");
});

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM9AgentApi(page);
});

const MESSAGES = "/cockpit?v=automation&automation_view=messages";

/** The waiting message as 自动化 shows it: typed, and waiting for the person. */
async function mockWaitingMessage(page: Page, present: () => boolean = () => true) {
  const hub = { schema: "oc.message-view/1", message, disposition: null, effective_disposition: "unread",
    observed_at: message.received_at, type: { id: "waiting", name: "等我回答", handling: "tell" },
    module: "work", waiting_on: "you", unseen: false, decision: null };
  await page.route("**/v1/automation/messages?*", (route) => route.fulfill({ json: {
    ok: true, schema: "oc.automation-messages/1", messages: present() ? [hub] : [], count: present() ? 1 : 0,
    truncated: false, observed_at: message.received_at } }));
  await page.route("**/v1/automation/message?*", (route) => route.fulfill({ json: { ok: true, ...hub, decisions: [] } }));
  await page.route("**/v1/attention", (route) => route.fulfill({ json: {
    ...quietAttentionFixture, items: present() ? [hub] : [], waiting: present() ? 1 : 0,
    modules: { ...quietAttentionFixture.modules, work: { waiting: present() ? 1 : 0, unseen: 0 } } } }));
}

for (const entry of [MESSAGES, "/m"]) test(`waiting lease message from ${entry} opens the Task question without answering it`, async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (request) => { if (request.method() !== "GET") writes.push(request.url()); });
  await mockWaitingMessage(page);
  if (entry === "/m") await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(entry);
  if (entry !== "/m") {
    // The list says who each message waits for, and the Work entry carries the count.
    const row = page.getByRole("button", { name: /Task #305 的 Claude Code/ });
    await expect(row).toContainText("等你");
    await expect(page.getByRole("navigation", { name: "业务导航" }).locator(".oc-application-navigation__domain-row", { has: page.locator('[data-navigation-id="work"]') }).locator(".oc-attention-mark")).toHaveText("1");
    await row.click();
  }
  await expect(page.getByRole("button", { name: "确认完成", exact: true })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "进入执行现场" })).toHaveCount(0);
  await page.getByRole("link", { name: "去回答问题", exact: true }).click();
  const url = new URL(page.url());
  if (entry === "/m") expect(url.pathname).toBe("/m/work");
  else {
    expect(url.searchParams.get("v")).toBe("work");
    // The Task's detail, not its graph: the question is answered there.
    expect(url.searchParams.get("work_view")).toBeNull();
  }
  expect(url.searchParams.get("task")).toBe("305");
  const question = entry === "/m" ? page.getByRole("form", { name: "回答 Agent 的问题" })
    : page.locator('.oc-resource-review[data-kind="question"]');
  await expect(question).toContainText("先复盘哪一道题？");
  expect(writes.filter((url) => new URL(url).pathname !== "/v1/usage/views")).toEqual([]);
});

test("the bell goes straight to the Task that waits, from any page", async ({ page }) => {
  await mockWaitingMessage(page);
  await page.goto("/cockpit?v=projects");
  const bell = page.getByRole("button", { name: "1 件事等你处理" });
  await expect(bell).toBeVisible();
  await bell.click();
  await page.getByRole("link", { name: /Task #305 的 Claude Code/ }).click();
  await expect(page).toHaveURL(/v=work&task=305/);
});

test("Refresh reads message authority and removes resolved lease waits", async ({ page }) => {
  let resolved = false;
  await mockWaitingMessage(page, () => !resolved);
  await page.goto(MESSAGES);
  await page.getByRole("button", { name: /Task #305 的 Claude Code/ }).click();
  await expect(page.getByRole("link", { name: "去回答问题", exact: true })).toBeVisible();
  resolved = true;
  await page.getByRole("button", { name: "刷新", exact: true }).click();
  await expect(page.getByRole("link", { name: "去回答问题", exact: true })).toHaveCount(0);
  await expect(page.getByText("现在没有等你的事。")).toBeVisible();
});
