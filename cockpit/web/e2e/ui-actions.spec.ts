import { expect, test, type Page } from "@playwright/test";
import type { UiActionCall } from "../../contract/ui-action.js";

async function installProposal(page: Page, call: UiActionCall, description: string): Promise<void> {
  return installProposalWith(page, call, description, "utterance");
}

async function installProposalWith(
  page: Page,
  call: UiActionCall,
  description: string,
  authorization: "utterance" | "preview" | "authority",
): Promise<void> {
  const id = "bot-00000000-0000-4000-8000-000000000001";
  await page.route("**/api/bot/runs**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/bot/runs") {
      const request = route.request().postDataJSON() as { question: string; context?: unknown; intent?: string };
      return route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({
          id,
          state: "awaiting_observation",
          question: request.question,
          context: request.context,
          intent: request.intent ?? "ask",
          steps: [{ sequence: 1, at: "2026-07-29T00:00:00Z", kind: "tool-call", summary: description }],
          pending: {
            kind: "effect",
            title: call.id,
            description,
            authorization,
            call: { call_id: "call-1", id: call.id, arguments: call.params },
          },
          created_at: "2026-07-29T00:00:00Z",
          updated_at: "2026-07-29T00:00:00Z",
          expires_at: "2026-07-29T00:05:00Z",
        }),
      });
    }
    const observation = route.request().postDataJSON() as { observation: string };
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id,
        state: "succeeded",
        question: description,
        intent: "ask",
        steps: [
          { sequence: 1, at: "2026-07-29T00:00:00Z", kind: "tool-call", summary: description },
          { sequence: 2, at: "2026-07-29T00:00:01Z", kind: "effect", summary: observation.observation },
        ],
        answer: {
          text: observation.observation,
          jumps: [],
          sources_used: ["fixture"],
          semantic_refs: [],
          tool_refs: [],
          catalog_revision: "fixture",
          llm_usage: { calls: 2, prompt_tokens: 10, completion_tokens: 2, total_tokens: 12, source: "provider" },
        },
        created_at: "2026-07-29T00:00:00Z",
        updated_at: "2026-07-29T00:00:01Z",
        expires_at: "2026-07-30T00:00:01Z",
      }),
    });
  });
}

async function askAndRun(page: Page, question: string): Promise<void> {
  await page.getByRole("button", { name: /展开 OC 助手/ }).click();
  await page.getByLabel("问系统").fill(question);
  await page.getByRole("button", { name: "问", exact: true }).click();
  // ★ 不再点「帮我操作」(S0-4):`authorization: "utterance"` 的效果自动执行。
  //   下面每个用例的 `toHaveURL` / `toBeVisible` 都会自动等待,不需要显式同步点。
}

const navigationCases = [
  { view: "home", start: "/?v=projects" },
  { view: "runs", start: "/" },
  { view: "cron", start: "/" },
  { view: "map", start: "/" },
  { view: "goals", start: "/" },
  { view: "projects", start: "/" },
  { view: "team", start: "/" },
  { view: "infra", start: "/" },
  { view: "onboarding", start: "/" },
] as const;

for (const item of navigationCases) {
  test(`UI Action 导航并验证 ${item.view}`, async ({ page }) => {
    await installProposal(page, { id: "ui.navigate", params: { view: item.view } }, `前往 ${item.view}`);
    await page.goto(item.start);
    await askAndRun(page, `前往 ${item.view}`);
    const expected = item.view === "home" ? new RegExp("/$") : new RegExp(`v=${item.view}`);
    await expect(page).toHaveURL(expected);
    await expect(page.locator(".oc-chat-a").getByText(`已进入 ${item.view}`, { exact: true })).toBeVisible();
  });
}

/**
 * ★ 负例:自动执行**只对 `utterance` 成立**。
 *
 * S0-4 放开的是导航这一档(可撤销、最高频)。`preview` 的语义是「模型补了未明确的副作用,
 * 冻结这个精确调用交人确认」—— 它必须还要人点。没有这条负例,「顺手把自动执行扩到
 * preview」是一次无声的改动:所有既有用例照样绿,而人在环那道门已经没了。
 */
test("preview 效果仍须人点 —— 自动执行不外溢", async ({ page }) => {
  await installProposalWith(
    page,
    { id: "ui.navigate", params: { view: "runs" } },
    "前往 runs",
    "preview",
  );
  await page.goto("/");
  await page.getByRole("button", { name: /展开 OC 助手/ }).click();
  await page.getByLabel("问系统").fill("前往 runs");
  await page.getByRole("button", { name: "问", exact: true }).click();

  // 按钮必须在,且在点它之前**不许**已经导航过去
  await expect(page.getByRole("button", { name: "帮我操作" })).toBeVisible();
  await expect(page).not.toHaveURL(/v=runs/);

  await page.getByRole("button", { name: "帮我操作" }).click();
  await expect(page).toHaveURL(/v=runs/);
});

const objectCases = [
  { ref: "area:venture", heading: "创业变现" },
  { ref: "goal:first-3-users", heading: "拿到 3 个外部真实用户" },
  { ref: "project:one-creator", heading: "One-Creator" },
  { ref: "role:cto", heading: "cto" },
  { ref: "team-resource:github", heading: "github" },
  { ref: "infra:core-host", heading: "Core Ubuntu Host" },
] as const;

for (const item of objectCases) {
  test(`UI Action 打开并验证对象 ${item.ref}`, async ({ page }) => {
    await installProposal(page, { id: "ui.select-object", params: { object_ref: item.ref } }, `打开 ${item.ref}`);
    await page.goto("/");
    await askAndRun(page, `打开 ${item.ref}`);
    await expect(page).toHaveURL(new RegExp(`obj=${encodeURIComponent(item.ref).replaceAll("%", "%")}`));
    await expect(page.getByRole("heading", { name: item.heading, exact: true })).toBeVisible();
    await expect(page.locator(".oc-chat-a").getByText(`已打开 ${item.ref}`, { exact: true })).toBeVisible();
  });
}

const filterCases = [
  { start: "/", view: "home", key: "act", value: "know" },
  { start: "/", view: "home", key: "f", value: "infra" },
  { start: "/?v=runs", view: "runs", key: "st", value: "blocked" },
  { start: "/?v=runs", view: "runs", key: "hold", value: "system" },
  { start: "/?v=projects", view: "projects", key: "dim", value: "area" },
  { start: "/?v=team", view: "team", key: "lens", value: "health" },
  { start: "/?v=infra", view: "infra", key: "axis", value: "gap" },
] as const;

for (const item of filterCases) {
  test(`UI Action 应用并验证筛选 ${item.view}.${item.key}=${item.value}`, async ({ page }) => {
    await installProposal(page, {
      id: "ui.apply-filter",
      params: { view: item.view, key: item.key, value: item.value },
    }, `筛选 ${item.key}=${item.value}`);
    await page.goto(item.start);
    await askAndRun(page, `筛选 ${item.key}=${item.value}`);
    await expect(page).toHaveURL(new RegExp(`${item.key}=${item.value}`));
    await expect(page.locator(".oc-chat-a").getByText(`已应用筛选 ${item.key}=${item.value}`, { exact: true })).toBeVisible();
  });
}
