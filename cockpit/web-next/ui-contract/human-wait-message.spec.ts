import { expect, test } from "@playwright/test";
import type { Message } from "@oc/contract/message";
import { messageExecutionHref } from "../../workspace/src/surfaces/today/message-execution";
import { mockM6TodayApi, mockM9WorkbenchApi, mockProbeApi } from "./fixtures";

const message: Message = {
  schema: "oc.message/1", message_id: "msg_copilot_wait", ref: "message://msg_copilot_wait",
  recipient_ref: "principal://e2e", producer_id: "automation.prefect", source_event_key: "waiting:attempt:approval-1",
  message_type: "automation.hitl.waiting", kind: "action_required", priority: "urgent",
  summary: "Task #128 的 Copilot 自动执行正在等你回答", instruction: "进入执行现场回答 Agent 的问题。",
  subject_refs: ["project://oc-company-workflow-pilot", "kanban://oc-company-workflow-pilot/_work/128", "session://omnigent/copilot-session"],
  evidence_refs: ["automation://attempt/fixture"], completion_policy: "source", state: "open",
  occurred_at: "2026-10-28T00:00:00Z", received_at: "2026-10-28T00:00:01Z",
  resolved_at: null, withdrawn_at: null, withdraw_reason: null, revision: 1, payload_digest: "a".repeat(64),
};

test("HITL navigation rejects ambiguous, malformed, resolved and unrelated messages", () => {
  const task = "kanban://oc-company-workflow-pilot/_work/128";
  for (const changes of [
    { producer_id: "untrusted" }, { message_type: "operations.component.red" },
    { state: "resolved" }, { state: "withdrawn" }, { completion_policy: "acknowledge" },
    { subject_refs: [task] }, { subject_refs: ["session://omnigent/one"] },
    { subject_refs: [task, "session://omnigent/one", "session://omnigent/two"] },
    { subject_refs: [task, "session://other/one"] },
    { subject_refs: [task, "session://omnigent/one?next=https://evil.test"] },
    { subject_refs: [task, "session://omnigent/../other"] },
    { subject_refs: [task, "kanban://other/_work/1", "session://omnigent/one"] },
  ]) expect(messageExecutionHref({ ...message, ...changes } as Message)).toBeNull();
  expect(messageExecutionHref({ ...message, subject_refs: [...message.subject_refs, ...message.subject_refs] })).toBe(messageExecutionHref(message));
});

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM6TodayApi(page);
  await mockM9WorkbenchApi(page);
});

for (const entry of ["/", "/m"]) test(`Copilot waiting message from ${entry} enters exact execution without approving and returns to inbox`, async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (request) => { if (request.method() !== "GET") writes.push(request.url()); });
  await page.route("**/api/messages?*", (route) => route.fulfill({ json: {
    ok: true, schema: "oc.message-page/1", messages: [{ schema: "oc.message-view/1", message,
      disposition: null, effective_disposition: "unread", observed_at: message.received_at }],
    next_cursor: null, source: { ok: true, state: "ready", owner: "message" },
  } }));
  if (entry === "/m") await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(entry);
  if (entry === "/") await page.getByRole("button", { name: /Task #128 的 Copilot/ }).click();
  await expect(page.getByRole("button", { name: "确认完成", exact: true })).toHaveCount(0);
  await page.getByRole("link", { name: "进入执行现场", exact: true }).click();
  const url = new URL(page.url());
  expect(url.searchParams.get("session")).toBe("copilot-session");
  expect(url.searchParams.get("project")).toBe("oc-company-workflow-pilot");
  expect(url.searchParams.get("task")).toBe("128");
  expect(url.searchParams.get("entry")).toBe("today");
  await expect(page.locator('iframe[title="OC Agent 执行现场"]')).toHaveAttribute("src", "https://runtime.example.test/__oc/workbench/c/copilot-session");
  await page.getByRole("link", { name: "返回待我处理", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "待我处理" })).toBeVisible();
  expect(writes).toEqual([]);
});

test("Refresh reads message authority and removes resolved Copilot waits", async ({ page }) => {
  let resolved = false;
  await page.route("**/api/messages?*", (route) => route.fulfill({ json: {
    ok: true, schema: "oc.message-page/1", messages: resolved ? [] : [{ schema: "oc.message-view/1", message,
      disposition: null, effective_disposition: "unread", observed_at: message.received_at }],
    next_cursor: null, source: { ok: true, state: "ready", owner: "message" },
  } }));
  await page.goto("/");
  await page.getByRole("button", { name: /Task #128 的 Copilot/ }).click();
  await expect(page.getByRole("link", { name: "进入执行现场", exact: true })).toBeVisible();
  resolved = true;
  await page.getByRole("button", { name: "刷新", exact: true }).click();
  await expect(page.getByRole("link", { name: "进入执行现场", exact: true })).toHaveCount(0);
  await expect(page.getByText("当前筛选下没有待处理事项。")).toBeVisible();
});

test("Message deep link cannot bypass execution workbench permission", async ({ page }) => {
  await page.route("**/api/me", (route) => route.fulfill({ json: {
    login_required: true, authed: true, user: "founder",
    principal: { kind: "founder", id: "e2e", permissions: ["automation.manage"] },
  } }));
  await page.goto(messageExecutionHref(message)!);
  await expect(page.getByRole("heading", { name: "无法确认执行现场权限" })).toBeVisible();
  await expect(page.locator("iframe")).toHaveCount(0);
});