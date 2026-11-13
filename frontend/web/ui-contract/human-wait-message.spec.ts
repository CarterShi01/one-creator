import { expect, test } from "@playwright/test";
import type { Message } from "@oc/contract/message";
import { messageTaskLink } from "../../workspace/src/surfaces/today/message-task";
import { mockM5Api, mockM6TodayApi, mockM9AgentApi, mockProbeApi } from "./fixtures";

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
    { producer_id: "untrusted" }, { producer_id: "automation.prefect" }, { message_type: "operations.component.red" },
    { subject_refs: ["project://algorithm_practice"] },
    { subject_refs: [task, "work://task/1"] },
    { subject_refs: ["work://task/305?next=https://evil.test"] },
    { subject_refs: ["work://task/../305"] },
    // The retired project-scoped identity is not parsed any more (ADR 0156).
    { subject_refs: ["kanban://algorithm_practice/_work/305"] },
  ]) expect(messageTaskLink({ ...message, ...changes } as Message)).toBeNull();
  expect(messageTaskLink({ ...message, subject_refs: [...message.subject_refs, ...message.subject_refs] })).toEqual(messageTaskLink(message));
  expect(messageTaskLink(message)?.href).toBe("/cockpit?v=work&work_view=dag&task=305");
  expect(messageTaskLink({ ...message, state: "resolved" })?.label).toBe("查看 Task");
});

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM9AgentApi(page);
});

for (const entry of ["/", "/m"]) test(`waiting lease message from ${entry} opens the Task question without answering it`, async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (request) => { if (request.method() !== "GET") writes.push(request.url()); });
  await page.route("**/v1/messages?*", (route) => route.fulfill({ json: {
    ok: true, schema: "oc.message-page/1", messages: [{ schema: "oc.message-view/1", message,
      disposition: null, effective_disposition: "unread", observed_at: message.received_at }],
    next_cursor: null, source: { ok: true, state: "ready", owner: "message" },
  } }));
  if (entry === "/m") await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(entry);
  if (entry === "/") await page.getByRole("button", { name: /Task #305 的 Claude Code/ }).click();
  await expect(page.getByRole("button", { name: "确认完成", exact: true })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "进入执行现场" })).toHaveCount(0);
  await page.getByRole("link", { name: "去回答问题", exact: true }).click();
  const url = new URL(page.url());
  if (entry === "/m") expect(url.pathname).toBe("/m/work");
  else {
    expect(url.searchParams.get("v")).toBe("work");
    expect(url.searchParams.get("work_view")).toBe("dag");
  }
  expect(url.searchParams.get("task")).toBe("305");
  const question = entry === "/m" ? page.getByRole("form", { name: "回答 Agent 的问题" })
    : page.locator(".oc-m5-lease").getByRole("form", { name: "回答 Agent 的问题" });
  await expect(question).toContainText("先复盘哪一道题？");
  expect(writes).toEqual([]);
});

test("Refresh reads message authority and removes resolved lease waits", async ({ page }) => {
  let resolved = false;
  await page.route("**/v1/messages?*", (route) => route.fulfill({ json: {
    ok: true, schema: "oc.message-page/1", messages: resolved ? [] : [{ schema: "oc.message-view/1", message,
      disposition: null, effective_disposition: "unread", observed_at: message.received_at }],
    next_cursor: null, source: { ok: true, state: "ready", owner: "message" },
  } }));
  await page.goto("/");
  await page.getByRole("button", { name: /Task #305 的 Claude Code/ }).click();
  await expect(page.getByRole("link", { name: "去回答问题", exact: true })).toBeVisible();
  resolved = true;
  await page.getByRole("button", { name: "刷新", exact: true }).click();
  await expect(page.getByRole("link", { name: "去回答问题", exact: true })).toHaveCount(0);
  await expect(page.getByText("当前筛选下没有待处理事项。")).toBeVisible();
});
