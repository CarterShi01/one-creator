import { expect, test, type Route } from "@playwright/test";
import type { ReconciliationRun } from "@oc/contract/agent-knowledge";
import type { KnowledgePromotionDetail } from "@oc/contract/project-knowledge";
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
  // The phone's Agent tab was retired (round two); 审阅 is a tab of its own and stays in the same document.
  await page.getByRole("navigation", { name: "主要导航" }).getByRole("link", { name: "审阅", exact: true }).click();
  await expect(page).toHaveURL(/\/m\/review$/);
  expect(await page.evaluate(() => document.documentElement.dataset.journey)).toBe(documentId);
  expect(modules.filter((url) => /workspace\/src\/(?:surfaces|floorplans)\//.test(decodeURIComponent(url)))).toEqual([]);
  await expect(page.locator(".oc-floorplan, .oc-context-shell, .oc-agent-directory")).toHaveCount(0);
  const nav = await page.getByRole("navigation", { name: "主要导航" }).boundingBox();
  expect(nav!.y + nav!.height).toBeLessThanOrEqual(845);
});

test("phone exact review confirms only the previewed digest and never silently approves a replacement plan", async ({ page }) => {
  let digest = "a".repeat(64), finalized = false;
  const decisions: { plan_digest: string; decision: string; idempotency_key: string }[] = [];
  const run = (): ReconciliationRun => ({
    schema_version: "oc.reconciliation-view/1", run_ref: "reconciliation://run/phone-review",
    selector: { kind: "upload" }, scope: {}, target_policy: { project_ref: "project://algorithm_practice" },
    state: finalized ? "finalized" : "awaiting_review", revision: 1, source_summary: [], plan_digest: digest,
    allowed_decisions: finalized ? [] : ["approve_exact", "dismiss"], receipts: finalized ? [{ receipt_ref: "project-receipt://phone", applied: true }] : [],
    created_at: "2026-11-12T10:00:00Z", updated_at: "2026-11-12T10:00:00Z",
    plan: { schema_version: "oc.reconcile-plan/1", plan_ref: "reconciliation-plan://phone", run_ref: "reconciliation://run/phone-review",
      plan_digest: digest, candidate_coverage: {}, created_at: "2026-11-12T10:00:00Z",
      operations: [{ operation_id: "one", owner: "project", action: "write_project_context", target_ref: "project://algorithm_practice",
        payload: { content: "需要保存的明确结论。" }, evidence_refs: ["upload://phone"], reason: "保存已核对结论。" }] },
  });
  await page.route("**/v1/reconciliation/run?*", (route) => route.fulfill({ json: run() }));
  await page.route("**/v1/reconciliation/decision", (route) => {
    const body = route.request().postDataJSON(); decisions.push(body);
    if (body.plan_digest !== digest) return route.fulfill({ status: 409, json: { detail: "计划已改变，请重新预览。" } });
    finalized = true; return route.fulfill({ json: run() });
  });
  await page.goto(`/m/review?kind=exact&run=${encodeURIComponent("reconciliation://run/phone-review")}`);
  await expect(page.getByText("保存已核对结论。")).toBeVisible();
  await page.getByRole("button", { name: "批准这一版计划" }).click();
  digest = "b".repeat(64);
  await page.getByRole("button", { name: "确认", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "计划已改变，请重新预览。" })).toBeVisible();
  expect(decisions[0]!.plan_digest).toBe("a".repeat(64));
  expect(decisions[0]!.idempotency_key).toMatch(/^[a-f0-9-]{36}$/);
  await expect(page.getByText("这一版更新已收到完成回执。")).toHaveCount(0);
  await page.getByRole("button", { name: "取消", exact: true }).click();
  await page.evaluate(() => window.dispatchEvent(new Event("cockpit-platform-resume")));
  await expect(page.getByText(digest, { exact: true })).toHaveCount(1);
  await page.getByRole("button", { name: "批准这一版计划" }).click();
  await page.getByRole("button", { name: "确认", exact: true }).click();
  await expect(page.getByText("这一版更新已收到完成回执。")).toBeVisible();
  expect(decisions.at(-1)!.plan_digest).toBe(digest);
  await expect(page).toHaveURL(/\/m\/review/);
});

test("phone Team review retains owner authority and never presents approval as applied", async ({ page }) => {
  const writes: unknown[] = [];
  let approved = false;
  await page.route("**/v1/team/drafts", (route) => route.fulfill({ json: { drafts: [{
    draft_id: "phone-draft", kind: "team_resource", status: approved ? "approved" : "pending", title: "改善资料核对",
    reason: "先核对引用来源再保存。", effect: "只调整明确的检查规则。", targets: [{ object_ref: "team-resource://source-check" }],
    legacy: { change: "先检查引用，再给结论。" },
  }] } }));
  await page.route("**/v1/team/draft-decision", (route) => {
    writes.push(route.request().postDataJSON()); approved = true;
    return route.fulfill({ json: { ok: true, decision: "approved", audit: { receipt_id: "phone-team-receipt" } } });
  });
  await page.goto("/m/review?kind=team");
  await expect(page.getByText("先核对引用来源再保存。")).toBeVisible();
  await page.getByRole("button", { name: "批准进入实施" }).click();
  await page.getByRole("textbox", { name: "审核说明" }).fill("仅批准预览的检查规则。");
  await page.getByRole("button", { name: "确认", exact: true }).click();
  await expect(page.getByText("审核已记录。批准的改动会自动发布到团队，稍后生效。")).toBeVisible();
  expect(writes).toEqual([{ draft_id: "phone-draft", decision: "approve", note: "仅批准预览的检查规则。" }]);
  await expect(page).toHaveURL(/\/m\/review/);
});

test("phone Project knowledge review previews the draft and submits the exact owner revision", async ({ page }) => {
  const id = `kpr_${"c".repeat(32)}`, writes: unknown[] = [];
  let state: "pending" | "applied" = "pending";
  const detail = (): KnowledgePromotionDetail => ({
    ok: true, promotion: {
      schema_version: "oc.project-knowledge-promotion/1", promotion_id: id, project: "algorithm_practice",
      task_id: "305", task_ref: "work://task/305", state, revision: 7, idempotency_key: "phone-promotion",
      genre: "design", path: "design/phone.md", title: "保存任务核对结论",
      draft_ref: "project://algorithm_practice/context/resources/draft.md", source_refs: ["work://task/305"],
      target_ref: "project://algorithm_practice/context/design/phone.md", target_location: "project-resource",
      target: { ref: "project://algorithm_practice/context/design/phone.md", genre: "design",
        location: "project-resource", relative_path: "documents/design/phone.md" },
      policy: { policy_id: "policy-phone", version: 1, approval: "required" }, requested_by: "e2e",
      created_at: "2026-11-12T10:00:00Z", updated_at: "2026-11-12T10:00:00Z",
      ...(state === "applied" ? { receipt: { ref: "project-receipt://phone", state: "applied" } } : {}),
    },
    draft: { ref: "project://algorithm_practice/context/resources/draft.md", content: "需要核对后保存的任务结论。", bytes: 42, etag: "draft-7", truncated: false },
  });
  await page.route("**/v1/project-knowledge/promotion?*", (route) => route.fulfill({ json: detail() }));
  await page.route("**/v1/project-knowledge/decision", (route) => {
    writes.push(route.request().postDataJSON()); state = "applied"; return route.fulfill({ json: detail() });
  });
  await page.goto(`/m/review?kind=promotion&project=algorithm_practice&promotion=${id}`);
  await expect(page.getByText("需要核对后保存的任务结论。")).toBeVisible();
  await page.getByRole("button", { name: "批准保存", exact: true }).click();
  expect(writes).toEqual([]);
  await page.getByRole("button", { name: "确认", exact: true }).click();
  await expect(page.getByText("资料已收到保存回执。")).toBeVisible();
  expect(writes).toEqual([{ promotion_id: id, decision: "approve", expected_revision: 7, note: "" }]);
  await expect(page).toHaveURL(/\/m\/review/);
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
