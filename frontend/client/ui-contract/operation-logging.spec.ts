import { expect, test } from "@playwright/test";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "../../web/ui-contract/fixtures";

test("a real Message action retains its operation through a later click, refetch and failure", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await page.route("**/v1/messages/*/read", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 150));
    await route.fallback();
  });
  await page.addInitScript(() => {
    type Entry = { operationId: string | null; type: string; content: Record<string, string | number> };
    const records: Entry[] = [];
    Object.assign(window, {
      operationTrace: records,
      oc: {
        platform: "win32",
        api: { request: async (request: { path: string; method: string; headers: Record<string, string>; body?: string }) => {
          const response = await fetch(request.path, {
            method: request.method, headers: request.headers,
            ...(request.body === undefined ? {} : { body: request.body }),
          });
          return { status: response.status, headers: { "content-type": "application/json" }, body: await response.text() };
        } },
        auth: {
          status: async () => ({ phase: "signed_in", origin: "https://fixture.invalid" }),
          signOut: async () => ({ phase: "signed_out", origin: null }),
          onChange: () => () => {},
        },
        server: {
          invoke: async () => ({ phase: "ready" }),
          compatibility: async () => ({ compatible: true }),
          onState: () => () => {},
        },
        diagnostics: { append: async (entry: Entry) => { records.push(entry); } },
        openAccount: async () => {},
        openExternal: async () => ({ opened: true }),
        openMenu: async () => {},
      },
    });
  });
  await page.goto("/cockpit?v=automation&automation_view=messages&msg=msg_0123456789abcdef01234567");
  await page.getByRole("button", { name: "标记已读", exact: true }).click();
  await expect(page.getByRole("button", { name: "标记已读", exact: true })).toHaveCount(0);
  const trace = () => page.evaluate(() => (window as Window & {
    operationTrace: { operationId: string | null; type: string; content: Record<string, string | number> }[];
  }).operationTrace);
  await expect.poll(async () => {
    const records = await trace();
    const action = records.findLast((entry) => entry.type === "action" && entry.content.name === "标记已读");
    const requests = records.filter((entry) => entry.type === "request" && entry.operationId === action?.operationId);
    return requests.some((entry) => entry.content.method === "POST" && entry.content.status === 200)
      && requests.some((entry) => entry.content.method === "GET" && String(entry.content.path).startsWith("/v1/automation/message"));
  }).toBe(true);
  await page.route("**/v1/messages/*/snooze", (route) => route.fulfill({
    status: 409, json: { error: "revision_conflict", detail: "private-server-detail" },
  }));
  await page.getByRole("button", { name: "两小时后提醒", exact: true }).click();
  await expect.poll(async () => (await trace()).some((entry) => entry.content.event === "mutation-failed")).toBe(true);
  const records = await trace();
  const failed = records.findLast((entry) => entry.type === "action" && entry.content.name === "两小时后提醒")!;
  expect(records.some((entry) => entry.type === "request" && entry.content.status === 409 && entry.operationId === failed.operationId)).toBe(true);
  expect(records.some((entry) => entry.content.event === "mutation-failed" && entry.operationId === failed.operationId)).toBe(true);
  expect(JSON.stringify(records)).not.toContain("private-server-detail");
});
