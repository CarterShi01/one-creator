import { expect, test, type Route } from "@playwright/test";
import axe from "axe-core";
import {
  mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi,
} from "./fixtures";

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
});

test("phone routes load no desktop surfaces and answer the authorized task question without leaving /m", async ({ page }) => {
  await page.route("**/v1/work/task?*", (route) => route.fulfill({ json: {
    id: "305", ref: "work://task/305", project: "algorithm_practice", title: "DP 状态定义复盘",
    description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: ["304"],
    context_ref: "work://task/305/context", dag: { root_id: "305", root_ids: ["305"], role: "root", size: 3 },
    execution: { mode: "automatic", hand: "claude-code", materials_committed: true }, revision: "rev-305",
  } }));
  const modules: string[] = [], answers: Record<string, unknown>[] = [];
  let questionId = "";
  page.on("request", (request) => {
    modules.push(request.url());
    if (new URL(request.url()).pathname === "/v1/work/lease/answer") answers.push(request.postDataJSON());
  });
  page.on("response", async (response) => {
    if (new URL(response.url()).pathname === "/v1/work/lease" && response.ok()) {
      const value = await response.json() as { lease?: { question?: { id: string } } };
      if (value.lease?.question) questionId = value.lease.question.id;
    }
  });
  await page.goto("/m/work?task=305");
  const documentId = await page.evaluate(() => { document.documentElement.dataset.journey = crypto.randomUUID(); return document.documentElement.dataset.journey; });
  const form = page.getByRole("form", { name: "回答 Agent 的问题" });
  await expect(form).toContainText("先复盘哪一道题？");
  await form.getByRole("textbox", { name: "你的回答" }).fill("先复盘编辑距离，保留验收标准。");
  await form.getByRole("button", { name: "发送回答" }).click();
  await expect(page.getByText("回答已保存，等待 Agent 继续。")).toBeVisible();
  expect(answers).toEqual([{ task_id: "305", answer: "先复盘编辑距离，保留验收标准。", question_id: questionId }]);
  expect(questionId).not.toBe("");
  await expect(page).toHaveURL(/\/m\/work\?task=305$/);
  await expect(page.getByRole("button", { name: "标记完成", exact: true })).toHaveCount(0);
  await page.getByRole("navigation", { name: "主要导航" }).getByRole("link", { name: "资料", exact: true }).click();
  await expect(page).toHaveURL(/\/m\/library$/);
  expect(await page.evaluate(() => document.documentElement.dataset.journey)).toBe(documentId);
  expect(modules.filter((url) => /workspace\/src\/(?:surfaces|floorplans)\//.test(decodeURIComponent(url)))).toEqual([]);
  await expect(page.locator(".oc-floorplan, .oc-context-shell, .oc-agent-directory")).toHaveCount(0);
  const nav = await page.getByRole("navigation", { name: "主要导航" }).boundingBox();
  expect(nav!.y + nav!.height).toBeLessThanOrEqual(845);
});

for (const kind of ["exact", "team", "promotion"]) test(`retired phone ${kind} review preserves a desktop handoff and submits no governance decision`, async ({ page }) => {
  const decisions: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && /draft-decision|reconciliation\/decision|project-knowledge\/decision/.test(new URL(request.url()).pathname)) decisions.push(request.url());
  });
  await page.goto(`/m/review?kind=${kind}`);
  await expect(page.getByRole("heading", { name: "请在桌面客户端继续" })).toBeVisible();
  await expect(page.getByRole("button", { name: /批准|确认保存/ })).toHaveCount(0);
  expect(decisions).toEqual([]);
});

test("phone cached Message appears on reload before any data response and offline writes never queue", async ({ page }) => {
  const text = "决定是否调整动态规划训练配比";
  await page.goto("/m");
  await expect(page.getByText(text, { exact: true })).toBeVisible();
  await expect.poll(() => page.evaluate(() => new Promise<boolean>((resolve, reject) => {
    const request = indexedDB.open("oc-query-cache");
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const db = request.result, value = db.transaction("queries").objectStore("queries").get("current");
      value.onsuccess = () => { resolve(value.result?.state?.client?.clientState?.queries.some((query: { queryKey: unknown[] }) => query.queryKey[0] === "hub") === true); db.close(); };
      value.onerror = () => { reject(value.error); db.close(); };
    };
  }))).toBe(true);
  const held: Route[] = [];
  let offline = false, writes = 0;
  await page.route("**/v1/**", (route) => { if (offline) return route.abort("internetdisconnected"); held.push(route); });
  page.on("request", (request) => { if (!["GET", "HEAD"].includes(request.method())) writes++; });
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText(text, { exact: true })).toBeVisible();
  await expect.poll(() => held.length).toBeGreaterThan(0);
  await page.getByRole("button", { name: "标记已读", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "正在确认当前账号" })).toBeVisible();
  expect(writes).toBe(0);
  offline = true;
  await Promise.all(held.map((route) => route.abort("internetdisconnected")));
  await expect(page.locator(".oc-cache-status")).toContainText("当前离线");
  await expect(page.getByText(text, { exact: true })).toBeVisible();
  expect(writes).toBe(0);
});

test("phone lease controls submit the observed control revision and require explicit stop confirmation", async ({ page }) => {
  const controls: { task_id: string; action: string; expected_control_revision: number }[] = [];
  page.on("request", (request) => { if (new URL(request.url()).pathname === "/v1/work/lease/control") controls.push(request.postDataJSON()); });
  await page.goto("/m/work?task=305");
  await page.getByRole("button", { name: "暂停", exact: true }).click();
  await expect(page.getByRole("button", { name: "继续", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "继续", exact: true }).click();
  await expect(page.getByRole("button", { name: "暂停", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "停止", exact: true }).click();
  expect(controls.map((value) => value.action)).toEqual(["pause", "resume"]);
  await page.getByRole("button", { name: "确认停止", exact: true }).click();
  await expect(page.getByText("当前没有 Agent 持有这项任务。")).toBeVisible();
  expect(controls).toEqual([
    { task_id: "305", action: "pause", expected_control_revision: 1 },
    { task_id: "305", action: "resume", expected_control_revision: 2 },
    { task_id: "305", action: "stop", expected_control_revision: 3 },
  ]);
  await expect(page).toHaveURL(/\/m\/work/);
});

for (const theme of ["paper", "cool", "ink", "abyss"]) test(`phone task response is accessible and readable with the ${theme} palette`, async ({ page }) => {
  await page.goto("/m/work?task=305");
  await expect(page.getByRole("form", { name: "回答 Agent 的问题" })).toBeVisible();
  await page.evaluate((value) => { document.documentElement.dataset.ocTheme = value; }, theme);
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async () => {
    const root = window as Window & { axe: { run: () => Promise<{ violations: { id: string; impact: string }[] }> } };
    return (await root.axe.run()).violations.map(({ id, impact }) => ({ id, impact }));
  });
  expect(violations).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});
