import { expect, test } from "@playwright/test";
import { holderOf, lifecycleLensOf } from "../src/work-item-lifecycle.js";
import { parseUiActionCall } from "../../contract/ui-action.js";
import type { AgentEvent } from "../../contract/agent.js";
import { emptyAgentTurn, reduceEvent } from "../src/agent/runState.js";
import { normalizeWorkbenchUrl, workbenchSessionUrl } from "../src/workbench-url.js";
/*
 * The panel's local-bot e2e coverage was retired wholesale: nine cases driven
 * by a mocked bot run (nav/object/filter/evidence actions, an object page's
 * typed context, preview-confirm-write, WorkItem creation, complex task
 * splitting, founder passthrough to infra-manager) plus their mock scaffolding
 * — they tested the in-browser local orchestrator, which no longer exists.
 *
 * Coverage gaps left behind, recorded here rather than pretended away: the
 * preview-confirm-zero-write path itself still exists, but it previously had
 * only bot-driven e2e coverage — the entry point is now a deterministic form
 * and needs a new set of e2e cases; the relay path's e2e needs an agent-API
 * mock that has not been written yet. Both are tracked as follow-up actions
 * — do not let them quietly disappear here.
 */

test("WorkItem 生命周期只由业务执行状态派生", () => {
  expect(lifecycleLensOf({ execution_state: "awaiting-acceptance" } as never)).toBe("blocked");
  expect(holderOf({ execution_state: "awaiting-acceptance" } as never)).toBe("human");
  expect(lifecycleLensOf({ execution_state: "running" } as never)).toBe("working");
  expect(holderOf({ execution_state: "running" } as never)).toBe("system");
  expect(lifecycleLensOf({ execution_state: "unknown" } as never)).toBe("unknown");
});

test("Workbench 构建 URL 不接受凭据、query/fragment 或生产 HTTP", () => {
  expect(normalizeWorkbenchUrl("https://runtime.example.test/")).toBe(
    "https://runtime.example.test/",
  );
  expect(normalizeWorkbenchUrl("https://user:secret@runtime.example.test/")).toBeNull();
  expect(normalizeWorkbenchUrl("https://runtime.example.test/?token=secret")).toBeNull();
  expect(normalizeWorkbenchUrl("https://runtime.example.test/#ticket=secret")).toBeNull();
  expect(normalizeWorkbenchUrl("javascript:alert(1)")).toBeNull();
  expect(normalizeWorkbenchUrl("https://runtime.example.test/base")).toBeNull();
  expect(normalizeWorkbenchUrl(
    "https://oc.example.test/", true, "https://oc.example.test",
  )).toBeNull();
  expect(normalizeWorkbenchUrl("http://runtime.example.test/", true)).toBeNull();
  expect(normalizeWorkbenchUrl("https://runtime.example.test/", true)).toBe(
    "https://runtime.example.test/",
  );
});

test("Workbench Session deep-link 只接受不透明 Provider id", () => {
  const base = "https://runtime.example.test/";
  expect(workbenchSessionUrl(base, "conv_abc-123.test~x")).toBe(
    "https://runtime.example.test/c/conv_abc-123.test~x",
  );
  expect(workbenchSessionUrl(base, "../settings")).toBe(base);
  expect(workbenchSessionUrl(base, "conv_1?token=secret")).toBe(base);
  expect(workbenchSessionUrl(base, "https://evil.example/c/1")).toBe(base);
  expect(workbenchSessionUrl(base, "x".repeat(257))).toBe(base);
});

function agentEvent(seq: number, type: string, payload: Record<string, unknown>): AgentEvent {
  return {
    event_id: `ev_${seq}`,
    seq,
    run_id: "run_1",
    session_id: "sess_1",
    type,
    created_at: 1,
    terminal: false,
    payload,
  };
}

test("Agent reducer 保真投影 approval 与 clarify 的动态选项", () => {
  const approval = reduceEvent(emptyAgentTurn("run_1"), agentEvent(1, "approval.requested", {
    approval_id: "ap_1",
    description: "Run command",
    command: "oc cron create daily-report",
    pattern_keys: ["oc cron *"],
    risk_level: "business-write",
    choices: ["once", "session", "always", "deny"],
  }));
  expect(approval.approval).toMatchObject({
    id: "ap_1",
    command: "oc cron create daily-report",
    patternKeys: ["oc cron *"],
    risk: "business-write",
    choices: ["once", "session", "always", "deny"],
  });

  const clarify = reduceEvent(approval, agentEvent(2, "clarify.requested", {
    clarify_id: "cq_1",
    question: "使用哪个时区？",
    choices_offered: ["Asia/Shanghai", "UTC"],
    input_mode: "single",
  }));
  expect(clarify.clarify).toEqual({
    id: "cq_1",
    question: "使用哪个时区？",
    choices: ["Asia/Shanghai", "UTC"],
    inputMode: "single",
  });
});

test("Agent reducer 保留结构化工具参数、标题和 usage", () => {
  let state = reduceEvent(emptyAgentTurn("run_1"), agentEvent(1, "tool.started", {
    tool_call_id: "tool_1",
    name: "cron_create",
    arguments: { schedule: "0 9 * * *", timezone: "Asia/Shanghai" },
  }));
  state = reduceEvent(state, agentEvent(2, "title.updated", { title: "创建日报 Cron" }));
  state = reduceEvent(state, agentEvent(3, "usage.final", {
    input_tokens: 120,
    output_tokens: 45,
    total_tokens: 165,
  }));
  expect(state.tools[0]?.args).toContain("Asia/Shanghai");
  expect(state.title).toBe("创建日报 Cron");
  expect(state.usage).toMatchObject({ totalTokens: 165, final: true });
});

test("UI Action 运行时协议对未知 ID 和畸形参数 fail-closed", () => {
  expect(parseUiActionCall({ id: "ui.arbitrary", params: { object_ref: "project:one-creator" } })).toBeNull();
  expect(parseUiActionCall({ id: "ui.navigate", params: { view: 42 } })).toBeNull();
  expect(parseUiActionCall({ id: "ui.apply-filter", params: { view: "home", key: "act" } })).toBeNull();
  expect(parseUiActionCall({ id: "ui.navigate", params: { view: "cron" } })).toEqual({
    id: "ui.navigate",
    params: { view: "cron" },
  });
  // layering: this function checks shape only, not the NavKey closed set —
  // that is checked at execution time elsewhere, so this must not assert
  // records is null
});

/**
 * Interaction-contract smoke coverage, pinning down behaviors that are
 * invisible but costly when they break.
 *
 * Picked deliberately for regressions nobody would notice right away: a fake
 * link silently pops a system dialog, a missing undo toast is just "one fewer
 * hint," a broken deep link only surfaces once someone shares the URL. This
 * class of bug can only be caught by assertions.
 */

test("收件箱默认使用列表,队列仍可显式选择", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "列表", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".oc-queue")).toHaveCount(0);

  await page.goto("/?mode=queue");
  await expect(page.getByRole("button", { name: "队列", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".oc-queue")).toBeVisible();
});

test("今日摘要把阻塞放进等人判断，不冒充正在推进", async ({ page }) => {
  await page.goto("/");
  const waiting = page.locator("article").filter({ hasText: "等待你的判断" }).first();
  const moving = page.locator("article").filter({ hasText: "正在推进" }).first();
  await expect(waiting.getByRole("button", { name: /Cockpit 切到 WorkItem 业务投影 阻塞/ })).toBeVisible();
  await expect(moving.getByRole("button", { name: /Cockpit 切到 WorkItem 业务投影/ })).toHaveCount(0);
});

test("语义引用不是链接:kanban:// 渲染成复制按钮,不是 <a>", async ({ page }) => {
  await page.goto("/?mode=list");
  const semantic = page.locator('a[href^="kanban:"], a[href^="repo:"], a[href^="oc-app:"], a[href^="memory:"]');
  await expect(
    semantic,
    "浏览器打不开这些 scheme —— 渲染成 <a> 会让人点出一个系统级『找不到应用』弹框",
  ).toHaveCount(0);
  await expect(page.locator(".oc-ref-copy").first()).toBeVisible();
});

test("人视角导航不复制真相:工作以 WorkItem 为主,历史只投权威索引,资源归空间", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "今日" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("button", { name: "空间", exact: true })).toBeVisible();

  await page.getByRole("navigation", { name: "主导航" }).getByRole("button", { name: "工作", exact: true }).click();
  expect(page.url()).toContain("v=runs");
  await expect(page.getByRole("heading", { name: "工作" })).toBeVisible();
  await expect(page.getByRole("group", { name: "生命周期" })).toBeVisible();
  await expect(page.getByRole("region", { name: "阻塞" })).toBeVisible();
  await expect(page.getByRole("region", { name: "进行中" })).toBeVisible();
  await expect(page.getByText("Cockpit 切到 WorkItem 业务投影")).toBeVisible();
  await expect(page.getByText("dev, qa").first()).toBeVisible();
  await expect(page.getByText("run 9012")).toHaveCount(0);
  await expect(page.getByText("dumper 接 usage 探头")).toHaveCount(0);
  await expect(page.locator('a[href^="kanban:"]'), "运行证据仍是语义引用,不做假链接").toHaveCount(0);

  await page.getByRole("button", { name: "历史记录" }).click();
  expect(page.url()).toContain("hist=1");
  await expect(page.getByRole("dialog", { name: "历史记录" })).toBeVisible();
  await expect(page.getByRole("region", { name: "回执历史" })).toBeVisible();
  await expect(page.locator('[data-record-type="answer"]')).toHaveCount(1);
  await expect(page.locator('[data-record-type="change"]')).toHaveCount(1);
  await expect(page.locator('[data-record-type="run"]')).toHaveCount(1);
  await expect(page.locator('[data-record-type="workitem"]')).toHaveCount(1);
  await expect(page.getByText("ask-20260728-001")).toBeVisible();
  await expect(page.locator('[aria-label="回执历史"] > article').first()).toHaveAttribute("data-record-type", "workitem");
  await expect(page.getByText(/WorkItem Artifact、回答、Card result 与记忆正文仍留在原真相源/)).toBeVisible();
  await expect(page.locator('a[href^="records:"], a[href^="goal:"], a[href^="snapshot:"]')).toHaveCount(0);

  // history is a modal drawer: navigation is blocked until it closes — the
  // cost of being demoted to a secondary surface, and the right cost, since
  // checking history is an off-path detour that should return to the main
  // line when done
  await page.getByRole("button", { name: "关闭历史记录" }).click();
  await expect(page.getByRole("dialog", { name: "历史记录" })).toBeHidden();

  await page.getByRole("navigation", { name: "主导航" }).getByRole("button", { name: "空间", exact: true }).click();
  expect(page.url()).toContain("v=map");
  expect(page.url()).toContain("kind=goals");
  await expect(page.getByRole("heading", { name: "目标" })).toBeVisible();
});

test("资源树默认深度为 Goal 1 / Project 2 / Team 2 / Infra 1,箭头可独立展开", async ({ page }) => {
  await page.goto("/?v=map&kind=goals");
  const nav = page.getByRole("navigation", { name: "主导航" });

  await expect(nav.getByRole("button", { name: "创业变现", exact: true })).toBeVisible();
  await expect(nav.getByRole("button", { name: "拿到 3 个外部真实用户", exact: true })).toHaveCount(0);
  await nav.getByRole("button", { name: "展开创业变现" }).click();
  await expect(nav.getByRole("button", { name: "拿到 3 个外部真实用户", exact: true })).toBeVisible();

  await nav.getByRole("button", { name: "项目", exact: true }).click();
  await expect(nav.getByRole("button", { name: "OS 本体", exact: true })).toBeVisible();
  await expect(nav.getByRole("button", { name: "One-Creator", exact: true })).toBeVisible();

  await nav.getByRole("button", { name: "基础设施", exact: true }).click();
  await expect(nav.getByRole("button", { name: "Hand", exact: true })).toBeVisible();
  const infraTree = nav.locator('.oc-resource-domain-block:has(button[aria-label="基础设施"])');
  await expect(infraTree.locator(".oc-resource-leaf"), "Infra 默认只露能力桶,不铺 34 个原子").toHaveCount(0);
});

test("资源叶子进入唯一对象页,显示定义、Gap、关系和真相源", async ({ page }) => {
  await page.goto("/?v=map&kind=projects");
  const nav = page.getByRole("navigation", { name: "主导航" });
  await nav.getByRole("button", { name: "One-Creator", exact: true }).click();

  expect(page.url()).toContain("obj=project%3Aone-creator");
  await expect(page.getByRole("heading", { name: "One-Creator" })).toBeVisible();
  await expect(page.getByText(/超级个体的上下文操作系统本体/)).toBeVisible();
  await expect(page.getByText("当前 Gap")).toBeVisible();
  await expect(page.getByRole("heading", { name: "基本信息" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "关系" })).toBeVisible();
  await expect(page.getByText("真相源")).toBeVisible();
  await expect(page.getByText("Cockpit 切到 WorkItem 业务投影")).toBeVisible();

  await page.getByRole("button", { name: "返回域总览" }).click();
  await expect(page.getByRole("heading", { name: "项目" })).toBeVisible();
  expect(page.url()).not.toContain("obj=");
});

test("Area/Goal 可披露定义进入对象页", async ({ page }) => {
  await page.goto("/?v=map&kind=goals&obj=area%3Aventure");
  await expect(page.getByRole("heading", { name: "创业变现" })).toBeVisible();
  await expect(page.getByText(/没有外部用户,所有架构判断都只是自洽/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "维护标准" })).toBeVisible();
  await expect(page.getByText(/每个季度至少有一条能收钱的线/)).toBeVisible();

  await page.getByRole("button", { name: "拿到 3 个外部真实用户" }).click();
  expect(page.url()).toContain("obj=goal%3Afirst-3-users");
  await expect(page.getByRole("heading", { name: "成功判据" })).toBeVisible();
  await expect(page.getByText("OC 有 3 个外部真实用户")).toBeVisible();
});

test("Hand 对象页区分 Engine 与 Machine 实例", async ({ page }) => {
  await page.goto("/?v=map&kind=infra&obj=infra%3Acodex-windows-dev");
  await expect(page.getByRole("heading", { name: "Codex on Local Windows Development Machine" })).toBeVisible();
  const properties = page.locator(".oc-object-properties");
  await expect(properties).toContainText("hand://codex-windows-dev");
  await expect(properties).toContainText("codex");
  await expect(properties).toContainText("machine://windows-dev");
  await expect(page.getByText("Hand", { exact: true }).first()).toBeVisible();
});

test("运行列表按影响×紧迫度排序,未分级落组尾且归档维度不上行", async ({ page }) => {
  await page.goto("/?v=runs");
  const rows = page.getByRole("region", { name: "进行中" }).locator("article.oc-run-row");
  await expect(rows).toHaveCount(3);

  // impact outranks urgency: critical/immediate first, high/soon next, and
  // anything missing a dimension is excluded from ranking and sorts last
  await expect(rows.nth(0)).toContainText("网关准入清单缓存失效");
  await expect(rows.nth(1)).toContainText("Context 编译链接入项目工作面");
  await expect(rows.nth(2)).toContainText("Panel 语义目录巡检");

  // unknown appears as unknown, never rendered as "lowest priority"
  await expect(rows.nth(2)).toContainText("未分级");
  await expect(rows.nth(0)).not.toContainText("未分级");

  // the list surfaces only decision dimensions; nature/intent/origin are
  // archival and stay in the detail view
  const top = rows.nth(0).getByLabel("工作项分类");
  await expect(top).toContainText("关键");
  await expect(top).toContainText("立即");
  await expect(top).not.toContainText("事故处置");
  await expect(top).not.toContainText("监控");
});

test("两排 chip:主镜头是生命周期,持球者计数跟随主镜头并写进 URL", async ({ page }) => {
  await page.goto("/?v=runs");
  const lenses = page.getByRole("group", { name: "生命周期" });
  const holders = page.getByLabel("持球者");

  // the default tab is "unresolved," not "all" — a backlog view should not
  // be crowded out by things already settled
  await expect(lenses.getByRole("button", { name: /^未完成 \d+$/ })).toHaveAttribute("aria-pressed", "true");
  await expect(lenses.getByRole("button", { name: /^等我处理 \d+$/ })).toBeVisible();
  await expect(lenses.getByRole("button", { name: /^已完成 \d+$/ })).toBeVisible();
  await lenses.getByText("更多筛选", { exact: true }).click();
  await expect(lenses.getByRole("button", { name: /^执行中 \d+$/ })).toBeVisible();
  // a zero-count tab is disabled, not hidden — "this tab is empty today" is
  // itself information
  await expect(lenses.getByRole("button", { name: "待启动 0" })).toBeDisabled();
  await expect(page.getByText("收口 Workflow 第二运行时")).toHaveCount(0);

  // the "ball in my court" chip counts everything non-terminal under the
  // unresolved tab
  await expect(holders.getByRole("button", { name: /^等我 \d+$/ })).toBeVisible();
  await expect(holders.getByRole("button", { name: /^系统 \d+$/ })).toBeVisible();

  await lenses.getByRole("button", { name: /^等我处理 \d+$/ }).click();
  expect(page.url()).toContain("st=blocked");
  // counts follow the primary lens — otherwise selecting "blocked" would
  // leave the "ball in my court" chip showing the full count while clicking
  // it yields nothing
  await expect(holders.getByRole("button", { name: "系统 0" })).toBeDisabled();
  await holders.getByRole("button", { name: /^等我 \d+$/ }).click();
  expect(page.url()).toContain("hold=human");

  await expect(page.getByText("Cockpit 切到 WorkItem 业务投影")).toBeVisible();
  await expect(page.getByText("Context 编译链接入项目工作面")).toHaveCount(0);

  await page.getByRole("button", { name: "清除" }).click();
  expect(page.url()).not.toContain("hold=");
  await lenses.getByRole("button", { name: /^未完成 \d+$/ }).click();
  expect(page.url()).not.toContain("st=");
  await expect(page.getByText("Context 编译链接入项目工作面")).toBeVisible();
});

test("终态档没有持球者那一排,行上也不再摆决策维度", async ({ page }) => {
  await page.goto("/?v=runs&st=done");
  // a terminal state has no ball-holder — disabling the whole row would just
  // look broken, so it is not rendered at all
  await expect(page.getByLabel("持球者")).toHaveCount(0);
  const rows = page.locator("article.oc-run-row");
  await expect(rows).toHaveCount(1);
  await expect(rows.nth(0)).toContainText("收口 Workflow 第二运行时");
  // "terminated" covers three underlying states, so the terminal row still
  // has to spell out which one
  await expect(rows.nth(0)).toContainText("已完成");
  // impact/urgency/risk answer "should this be worked on now," which has no
  // input for something already settled
  await expect(rows.nth(0).getByLabel("工作项分类")).toHaveCount(0);
  await expect(rows.nth(0)).not.toContainText("未分级");
});

test("行上只留例外:系统推进退成图标,常态决策值不占对比度", async ({ page }) => {
  await page.goto("/?v=runs");
  const rows = page.getByRole("region", { name: "进行中" }).locator("article.oc-run-row");

  // critical/immediate surface upward; medium/normal/low do not (the detail
  // page still shows everything)
  const top = rows.nth(0);
  await expect(top).toContainText("关键");
  await expect(top).toContainText("立即");
  const migration = rows.nth(1);
  await expect(migration.getByLabel("工作项分类")).toHaveCount(0);

  // only "waiting on me" speaks up; system-driven progress recedes to an
  // icon, with the meaning carried in the aria-label
  await expect(rows.nth(0).getByLabel("系统推进")).toBeVisible();
  await expect(rows.nth(0)).not.toContainText("系统推进");
});

test("Overview 消息按专属 board 回链 WorkItem，不要求工作列表预取 Overview", async ({ page }) => {
  await page.goto("/?v=runs");
  await expect(page.getByRole("button", { name: /^查看指向此工作项的 \d+ 条消息$/ })).toHaveCount(0);
  await page.goto("/?v=home&wi=wi_fixture_projection");
  await expect(page.locator("article.oc-card").first()).toBeVisible();
  await page.getByRole("button", { name: "回到工作项:Cockpit 切到 WorkItem 业务投影" }).first().click();
  expect(page.url()).toContain("v=workitem");
  await expect(page.getByRole("heading", { name: "Cockpit 切到 WorkItem 业务投影" })).toBeVisible();
});

test("落点靠 ref 精确相等推出,撞不上就不连", async ({ page }) => {
  await page.goto("/");
  // this fixture ID belongs to a different, strict work unit — it must
  // link to its own WorkItem exactly, never mistakenly to the current one
  const otherUnit = page.locator("article.oc-card").filter({ hasText: "待分诊的上游卡" }).first();
  await expect(otherUnit).toBeVisible();
  await expect(otherUnit.getByRole("button", { name: "回到工作项:Cockpit 切到 WorkItem 业务投影" })).toHaveCount(0);
  await expect(otherUnit.getByRole("button", { name: "回到工作项:网关准入清单缓存失效" })).toHaveCount(1);

  const linked = page.locator("article.oc-card").filter({ hasText: "公网端点准入机制选型" }).first();
  await expect(linked.getByRole("button", { name: "回到工作项:Cockpit 切到 WorkItem 业务投影" })).toHaveCount(1);
});

test("triage 不改变工作项状态,角标数与点进去看到的条数一致", async ({ page }) => {
  await page.goto("/?v=home&wi=wi_fixture_projection");
  const scopedCards = page.locator("article.oc-card");
  await expect(scopedCards.first()).toBeVisible();
  const linkedCount = await scopedCards.count();
  expect(linkedCount).toBeGreaterThan(0);
  // a targeted query bypasses triage: collapsing one item leaves the count
  // unchanged, so the badge does not fight the list
  await page.getByRole("button", { name: "收起" }).first().click();
  await expect(scopedCards).toHaveCount(linkedCount);

  await page.goto("/?v=runs");
  // a message is an event, state is a property — dismissing a message does
  // not move the work item out of "blocked x waiting on me"
  await expect(page.getByRole("group", { name: "生命周期" })
    .getByRole("button", { name: /^等我处理 \d+$/ })).toBeVisible();
  await expect(page.getByLabel("持球者").getByRole("button", { name: /^等我 \d+$/ })).toBeVisible();
  const blocked = page.getByRole("region", { name: "阻塞" });
  await expect(blocked).toContainText("Cockpit 切到 WorkItem 业务投影");
  await expect(blocked.getByRole("button", { name: /^查看指向此工作项的 \d+ 条消息$/ })).toHaveCount(0);
});

test("工作项详情把七个维度分成决策与归档两组", async ({ page }) => {
  await page.goto("/?v=workitem&workitem=wi_fixture_projection");
  const decision = page.getByLabel("工作项决策维度");
  const archive = page.getByLabel("工作项归档维度");
  await expect(decision).toContainText("影响:高");
  await expect(decision).toContainText("时间尺度:本周期");
  await expect(archive).toContainText("性质:迁移");
  await expect(archive).toContainText("来源:创始人");
  await expect(archive).toContainText("#workitem");
  await expect(decision).not.toContainText("性质");
});

test("工作项详情使用 opaque 深链并展示业务目标、聚合与 root 子图", async ({ page }) => {
  await page.goto("/?v=runs");
  await page.getByRole("button", { name: "查看工作项详情:Cockpit 切到 WorkItem 业务投影" }).click();

  expect(page.url()).toContain("v=workitem");
  expect(page.url()).toContain("workitem=wi_fixture_projection");
  await expect(page.getByRole("heading", { name: "工作项详情" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "主导航" }).getByRole("button", { name: "工作", exact: true }))
    .toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("region", { name: "工作项目标" })).toContainText("业务改变");
  await expect(page.getByRole("region", { name: "成功判据" })).toContainText("WorkItem 是业务主对象");
  await expect(page.getByRole("region", { name: "约束", exact: true })).toContainText("第二套本地执行 authority");
  await expect(page.getByRole("region", { name: "执行摘要" })).toContainText("全部 4");
  await expect(page.getByRole("region", { name: "Context 与正式产物" })).toContainText("Work Unit");
  await expect(page.getByRole("region", { name: "Card 执行边界" })).toContainText("看板");
  await expect(page.getByRole("region", { name: "执行子图" }).locator(".oc-cardgraph-node")).toHaveCount(4);
  await expect(page.getByText(/A2A Task|Attempt|Backend 执行细节/)).toHaveCount(0);

  await page.getByRole("button", { name: "工作列表" }).first().click();
  expect(page.url()).toContain("v=runs");
  await expect(page.getByRole("heading", { name: "工作" })).toBeVisible();
});

test("Run 深链保持 Card 运行详情,不劫持成 WorkItem", async ({ page }) => {
  await page.goto("/?v=run&run=one-creator%2Fwi_fixture_projection-cockpit%3A312");
  await expect(page.getByRole("heading", { name: "运行详情" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "dumper 接 usage 探头" })).toBeVisible();
  await expect(page.getByRole("region", { name: "执行子图" })).toBeVisible();
  await expect(page.getByText("A2A Task")).toHaveCount(0);
});

test("Run 详情按 board 与 card 精确匹配并绘制执行子图", async ({ page }) => {
  await page.goto("/?v=run&run=one-creator%2Fwi_fixture_projection-cockpit%3A318");
  await expect(page.getByRole("heading", { name: "运行详情" })).toBeVisible();
  const graph = page.getByRole("region", { name: "执行子图" });
  await expect(graph.locator(".oc-cardgraph-node")).toHaveCount(4);
  await expect(graph.locator(".oc-cardgraph-edge")).toHaveCount(3);
  await expect(graph).toContainText("跨域主路选型");
  await expect(graph.getByRole("status")).toHaveCount(0);
});

test("截断的 Card 子图必须显式告知人图不完整", async ({ page }) => {
  await page.goto("/?v=run&run=one-creator%2Fwi_fixture_running-context%3A402");
  await expect(page.getByRole("heading", { name: "运行详情" })).toBeVisible();
  const graph = page.getByRole("region", { name: "执行子图" });
  await expect(graph.locator(".oc-cardgraph-node")).toHaveCount(2);
  await expect(graph.locator(".oc-cardgraph-edge")).toHaveCount(1);
  await expect(graph).toContainText("上游一");
  await expect(graph.getByRole("status")).toContainText("这张图被截断了");
});

test("失效 Run 深链保持诚实空态,不从会话补状态", async ({ page }) => {
  await page.goto("/?v=run&run=one-creator%2Fwi_fixture_projection-cockpit%3A999999");
  await expect(page.getByRole("alert")).toContainText("这个页面暂时不可用");
  await expect(page.getByRole("button", { name: "重试这个页面" })).toBeVisible();
});

test("验收 WorkItem 只生成记忆候选:人写结论后才落 project memory,并回链 receipt", async ({ page }) => {
  let submitted: Record<string, unknown> | null = null;
  await page.route("**/api/intent", async (route) => {
    submitted = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: "it-memory-from-run",
        state: "applied",
        audit: {
          state: "recorded",
          receipt_id: "it-memory-from-run",
          ref: { label: "records://it-memory-from-run", href: "records://it-memory-from-run" },
        },
      }),
    });
  });

  await page.goto("/?v=runs&hist=1");
  const remember = page.getByRole("button", { name: "沉淀为项目记忆" });
  await expect(remember).toHaveCount(2);
  await remember.first().click();
  await expect(page.getByRole("dialog", { name: "记一条到大脑" })).toBeVisible();
  await expect(page.getByLabel("写到哪个项目的记忆")).toHaveValue("one-creator");
  await expect(page.getByLabel("标题")).toHaveValue("WorkItem wi_fixture_accepted 复盘");
  await expect(page.getByRole("button", { name: /records:\/\/workitem:wi_fixture_accepted:accepted/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "确认应用" })).toBeDisabled();

  const conclusion = "部署类 Run 必须把恢复命令与可执行验收写进同一份交接。";
  await page.getByLabel("正文").fill(conclusion);
  await page.getByRole("button", { name: "确认应用" }).click();
  await expect(page.getByText("已应用 · it-memory-from-run")).toBeVisible();
  expect(submitted).toMatchObject({
    target: "memory",
    slug: "one-creator",
    content: conclusion,
    source_ref: "records://workitem:wi_fixture_accepted:accepted",
  });
});

test("分诊有就地撤销:按 E 收起后弹出可撤销的 toast,并能撤回来", async ({ page }) => {
  await page.goto("/?mode=list");
  const cards = page.locator("article.oc-card");
  await expect(cards.first()).toBeVisible();
  const before = await cards.count();
  expect(before).toBeGreaterThan(1);

  await page.locator("body").press("e");

  const toast = page.locator(".oc-toast");
  await expect(toast, "破坏性操作必须有反馈").toBeVisible();
  await expect(page.locator('[role="status"]'), "读屏也要能听见").not.toBeEmpty();
  await expect(cards).toHaveCount(before - 1);

  await toast.getByRole("button", { name: "撤销" }).click();
  await expect(cards, "撤销必须真的把那条放回来").toHaveCount(before);
});

test("视图/筛选/排序/对象都在 URL 里,刷新与后退都成立", async ({ page }) => {
  await page.goto("/?v=team&lens=catalog&q=kanban");
  await expect(page.getByRole("tab", { name: "资源目录" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByLabel("搜索团队")).toHaveValue("kanban");
  await expect(page.locator(".oc-mark").first(), "命中要被标出来").toBeVisible();

  // opening an object page changes the URL, and back returns to the
  // original catalog lens
  await page.locator(".oc-table tbody tr").first().click();
  await expect(page.locator(".oc-object-page")).toBeVisible();
  expect(page.url()).toContain("obj=team-resource%3A");
  await page.goBack();
  await expect(page.locator(".oc-object-page"), "后退键的社会契约是『回到上一个视图』").toHaveCount(0);
  await expect(page.getByRole("tab", { name: "资源目录" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByLabel("搜索团队")).toHaveValue("kanban");
});

test("基础设施原子进入对象页,后退恢复库存表", async ({ page }) => {
  await page.goto("/?v=infra");
  const firstRow = page.locator(".oc-table tbody tr").first();
  const name = (await firstRow.locator("td").first().innerText()).trim();
  await firstRow.click();

  await expect(page.locator(".oc-object-page")).toBeVisible();
  await expect(page.locator(".oc-object-head")).toContainText(name.split(/\s/)[0]);
  expect(page.url()).toContain("obj=infra%3A");
  await expect(page.getByRole("heading", { name: "恢复方式" })).toBeVisible();
  await page.goBack();
  await expect(page.locator(".oc-table").first()).toBeVisible();
});

test("表头可排序且写进 URL", async ({ page }) => {
  await page.goto("/?v=infra");
  await page.getByRole("button", { name: "名称" }).first().click();
  expect(page.url()).toContain("sortInfra=name");
  await expect(page.locator('th[aria-sort="ascending"]').first()).toBeVisible();
});

/**
 * Budget is read-only in the panel. This assertion is a governance
 * requirement, not a UI preference: the mismatch between actual share and
 * budget is the very output the learner is measured on, so if the panel let
 * budget be edited, mismatch could be made to vanish by adjusting the
 * denominator instead of fixing the behavior. This class of constraint can
 * only be held by an assertion — adding an input field would compile fine.
 */
test("目标频道无任何编辑控件(配额不得被被测者修改)", async ({ page }) => {
  await page.goto("/?v=goals");
  const section = page.locator("section").first();
  await expect(section.locator("input, textarea, select"), "配额是控制器,不是数据").toHaveCount(0);
});

/**
 * First-class objects must be visible while collapsed. A design note
 * warned that without these names appearing in code, the frontend would
 * degrade into a plain system-monitoring panel — and that prediction came
 * true once already, during an earlier refactor. A name that requires a
 * click to see is no name at all, so this assertion checks default
 * visibility, not merely presence in the DOM.
 */
test("一等对象在折叠态就可见,且无底座的域标黄", async ({ page }) => {
  await page.goto("/?v=goals");
  const venture = page.locator("article").filter({ hasText: "创业变现" }).first();
  await expect(venture.getByText("Opportunity", { exact: true })).toBeVisible();
  await expect(venture.getByRole("button", { expanded: false }), "而且它还是折叠着的").toBeVisible();

  // a declared name with no project working on it is itself a gap card,
  // and must not pass silently
  const network = page.locator("article").filter({ hasText: "人脉渠道" }).first();
  await expect(network.getByText("Touchpoint", { exact: true })).toBeVisible();
  await expect(network.getByText("⚠ 只有名字,没有底座")).toBeVisible();
});

test("领域展开进 URL:两个海拔可深链、可后退", async ({ page }) => {
  await page.goto("/?v=goals");
  // the collapsed state answers only "is this area healthy" — the goal is
  // a next layer visible only when expanded
  const tile = page.locator("article").filter({ hasText: "创业变现" }).first();
  await expect(tile).toBeVisible();
  await tile.getByRole("button", { expanded: false }).click();
  expect(page.url()).toContain("area=venture");
  await expect(tile.getByText("拿到 3 个外部真实用户"), "展开后该域的目标必须出现").toBeVisible();

  await page.goBack();
  await expect(tile.getByRole("button", { expanded: false })).toBeVisible();
});

/**
 * The deck's primary split is actionability. This checks not merely that a
 * filter exists, but that chaining two lenses keeps counts honest — if
 * selecting "waiting on my decision" left an origin chip still showing the
 * full count while clicking it produced nothing, a badge that stops matching
 * is a badge nobody trusts again.
 */
test("Overview 只返回有界待决策项,可行动性镜头保持计数一致", async ({ page }) => {
  await page.goto("/?mode=list");
  const decide = page.getByRole("button", { name: /等我拍板/ });
  await expect(decide).toBeVisible();

  const before = await page.locator("article.oc-card").count();
  await decide.click();
  expect(page.url()).toContain("act=decide");
  const after = await page.locator("article.oc-card").count();
  expect(before).toBeGreaterThan(0);
  expect(after, "Overview 的每一项都是 OC App 当前待决策项").toBe(before);

  // an origin chip's count must be the count within the primary lens
  const digest = page.getByRole("button", { name: /^早报/ });
  const n = Number((await digest.innerText()).replace(/\D+/g, "") || "0");
  expect(n, "主镜头选了拍板后,早报(纯知情)应当一条不剩").toBe(0);
});

/**
 * Infra's third lens answers "what card am I missing" — the first two lenses
 * answer "what do I have." Without it, a gap can only be found by a person
 * scanning dozens of rows by hand, and something nobody is looking for might
 * as well not exist.
 */
test("基建有缺口镜头,且分段按缺口种类而不是按桶", async ({ page }) => {
  await page.goto("/?v=infra&axis=gap");
  await expect(page.getByRole("tab", { name: /哪张牌不在手/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(
    page.getByRole("heading", { name: /不在手上|坏了|探不到|恢复路径/ }).first(),
    "分段标题必须是缺口种类,不是桶名",
  ).toBeVisible();
});

/**
 * 第四镜头「能用什么」—— 前三个镜头都用组件回答"我有什么",这个用**能力**回答
 * "我现在实际能调动什么"。桥是 `backed_by` 边:roster/catalog 只说 bind 了什么,
 * 不说能不能用;这里才是"能不能用"唯一的读口。
 */
test("第四镜头按能力列出撑着它的组件,后端故障时徽标带数", async ({ page }) => {
  await page.goto("/?v=infra&axis=backing");
  await expect(page.getByRole("tab", { name: "能用什么" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("columnheader", { name: "能力" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "撑着它的组件" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "后端状态" })).toBeVisible();

  // fixture 里 bridge-socat-browser 是唯一 health:red 且带 impacted_capabilities 的组件,
  // 撑着能力 a-browser —— 它必须在表里、且状态列点出"用不了"。
  const row = page.locator(".oc-table tbody tr").filter({ hasText: "a-browser" });
  await expect(row).toBeVisible();
  await expect(row).toContainText("bridge-socat-browser");
  await expect(row).toContainText("这个能力现在用不了");

  // 镜头徽标上的数是"故障中的后端"条数,不是能力总数;导航栏上就该看到这条红提前预警。
  await expect(page.getByRole("tab", { name: "能用什么" })).toContainText("1");
});

/**
 * 实测面 —— 声明面下面那一块。三条断言各守一种会骗人的画法。
 *
 * 最要紧的是第三条:**声明了却从没上报过的席位必须占一行**。只列上报过的席位,
 * 会恰好把「装完就再没动静」的那台藏起来 —— 而那正是唯一需要人去看一眼的一行。
 */
test("实测面把在场画成三态,并且给没上报过的席位留一行", async ({ page }) => {
  await page.goto("/?v=infra");
  const table = page.locator(".oc-table").filter({ hasText: "在做什么" });
  await expect(table).toBeVisible();

  const runner = table.locator("tbody tr").filter({ hasText: "Codex on Core Host" });
  await expect(runner).toContainText("自动");
  await expect(runner, "在跑的卡要看得见,不能只显示一个『忙』").toContainText("one-creator");

  const human = table.locator("tbody tr").filter({ hasText: "Claude Code on Local Windows" });
  await expect(human).toContainText("人在开");
  await expect(human, "交互席位报的是它此刻在哪个项目").toContainText("monge-ai");

  const silent = table.locator("tbody tr").filter({ hasText: "Hermes Core Hand" });
  await expect(silent, "声明了但没上报过的席位照样在表里").toBeVisible();
  await expect(silent, "没上报过 ≠ 离线,措辞不许说成后者").toContainText("没上报过");
  await expect(silent).not.toContainText("离线");
});

/**
 * 存量入口默认折叠 —— 它按定义永远不空(人总在没接入的目录里干活),
 * 而基建页的主问题是「我的系统还好吗」。展开当默认会把主问题挤下去。
 *
 * 展开后必须给得出下一步:当前目录内的 Agent `/adopt`,加一个「不是项目」。
 * 只列不给出路的清单会变成第二个收件箱。
 */
test("存量入口默认折叠,展开后每条都给得出下一步", async ({ page }) => {
  await page.goto("/?v=infra");
  const band = page.getByRole("button", { name: "存量入口" });
  await expect(band).toBeVisible();
  await expect(band).toHaveAttribute("aria-expanded", "false");
  await expect(band, "fixture 里有 1 个候选目录").toContainText("1");

  await band.click();
  await expect(band).toHaveAttribute("aria-expanded", "true");
  const card = page.locator(".oc-surface").filter({ hasText: "crawler-rewrite" });
  await expect(card).toContainText("在 Agent 内运行 /adopt");
  await expect(card, "后台 Activity 不读取或展示 Session 正文").not.toContainText("把这个爬虫改成异步的");
  await expect(card.getByRole("button", { name: "不是项目" })).toBeVisible();
});

/**
 * 异常带「波及面排序」—— severity 同档时,单靠红/黄分不出先修哪个。
 * `bridge-socat-browser` 挂了会让 `a-browser` 静默失能,这条数必须显式露出来,
 * 不能压进一句"故障"里让人自己猜严重程度。
 */
test("异常带展开后按波及面标出会失能的能力", async ({ page }) => {
  await page.goto("/?v=infra");
  await page.getByRole("button", { name: "需要你处理" }).click();
  const alert = page.locator(".oc-surface").filter({ hasText: "bridge-socat-browser" });
  await expect(alert).toBeVisible();
  await expect(alert, "波及面数不参与截断,得是这一行里能看到的东西").toContainText("失能 1");
});

/**
 * 声明带(FindingsBand)与异常带刻意分开:声明对不上是**去改 YAML**,
 * 不是**去重启**——两类问题混在一条带里,人得先分辨才能行动,那道分辨本该由界面替他做完。
 * 默认折叠(慢变量,不该跟 doctor 的红抢注意力),点开才看得到逐条内容。
 */
test("声明对不上单独成带,默认折叠,展开显示逐条声明层问题", async ({ page }) => {
  await page.goto("/?v=infra");
  const band = page.getByRole("button", { name: "声明对不上" });
  await expect(band).toBeVisible();
  await expect(band, "fixture 的 infraFindings 有 3 条").toContainText("3");
  await expect(band).toHaveAttribute("aria-expanded", "false");

  await band.click();
  await expect(band).toHaveAttribute("aria-expanded", "true");
  await expect(
    page.getByText(/declared_by 指向仓内不存在.*notebook/),
    "逐条原文照抄 graph_findings() 的输出,不是摘要",
  ).toBeVisible();
});

test("主题持久化:切换后刷新仍是那个主题", async ({ page }) => {
  await page.goto("/");
  const before = await page.evaluate(() => document.documentElement.getAttribute("data-theme"));
  // the locator must target the theme button precisely: the adjacent
  // density button's aria-label also starts with "current...", so a loose
  // pattern plus first() would hit density instead, and the test would
  // silently test the wrong thing
  await page.getByRole("button", { name: "切换主题" }).click();
  const after = await page.evaluate(() => document.documentElement.getAttribute("data-theme"));
  expect(after).not.toBe(before);

  await page.reload();
  const afterReload = await page.evaluate(() => document.documentElement.getAttribute("data-theme"));
  expect(afterReload, "刷新即丢的开关不是设置,是玩具").toBe(after);
});

test("密度切换也持久化", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /切到紧凑|切到舒适/ }).click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-density", "compact");
});

test("状态芯片报了异常就要给得出路径(逐源健康 + 立即重取)", async ({ page }) => {
  await page.goto("/");
  await page.locator(".oc-status-chip").click();
  const pop = page.locator(".oc-popover");
  await expect(pop).toBeVisible();
  await expect(pop.getByText("资源状态")).toBeVisible();
  await expect(pop.getByText("基础设施", { exact: true })).toBeVisible();
  await expect(pop.getByRole("button", { name: "重新读取" })).toBeVisible();
});

test("系统健康把逐源状态与存储收据排成可读卡片,不把键名挤成竖排", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/?v=onboarding&system=health");
  await expect(page.getByRole("heading", { name: "数据源", level: 2 })).toBeVisible();
  const storage = page.locator('section[aria-labelledby="storage-health-title"]');
  const cards = storage.locator("article");
  await expect(cards).toHaveCount(9);
  const first = await cards.first().boundingBox();
  expect(first, "存储健康卡必须有可读尺寸").not.toBeNull();
  expect(first!.width, "卡片太窄会把指标键逐字折行").toBeGreaterThan(250);
  const metric = cards.first().locator("dl > div").first();
  const metricBox = await metric.boundingBox();
  expect(metricBox, "指标行必须可见").not.toBeNull();
  expect(metricBox!.height, "指标行不应被压成多行竖排").toBeLessThan(36);
});

/**
 * Clickability: Tailwind's Preflight reset button cursor to default. This
 * assertion exists because a Preflight change like that during a Tailwind
 * upgrade compiles fine — it just quietly makes the whole screen feel
 * unresponsive to the touch, and nobody files a bug for that, they just feel
 * the frontend is a bit off.
 */
test("能点的东西必须是手型光标", async ({ page }) => {
  // the segmented control lives only on the deck, area filters and lenses
  // only on the team portal — each page checks its own, never the other's
  await page.goto("/?mode=list");
  for (const sel of [".oc-chip", ".oc-segment > button", ".oc-rail-item"]) {
    const el = page.locator(sel).first();
    await expect(el).toBeVisible();
    expect(await el.evaluate((e) => getComputedStyle(e).cursor), `${sel} 应当是 pointer`).toBe("pointer");
  }

  await page.goto("/?v=team");
  for (const sel of [".oc-lens", ".oc-table tbody tr"]) {
    const el = page.locator(sel).first();
    await expect(el).toBeVisible();
    expect(await el.evaluate((e) => getComputedStyle(e).cursor), `${sel} 应当是 pointer`).toBe("pointer");
  }
});

test("枚举型标签(筛选 chip / 透镜)悬停要抬起并变色", async ({ page }) => {
  await page.goto("/?v=team");

  // pick one that is neither selected nor disabled: those states follow a
  // different hover rule
  const chip = page.locator('.oc-chip[aria-pressed="false"]:not(:disabled)').first();
  await expect(chip).toBeVisible();
  const before = await chip.evaluate((el) => {
    const cs = getComputedStyle(el);
    return { t: cs.transform, bg: cs.backgroundColor };
  });

  await chip.hover();
  /*
   * Poll instead of reading immediately after hover: the hover style has a
   * 120ms transition, and under load (parallel workers) that frame may not
   * have run yet, reading back the initial value instead. Observed in
   * practice: stable single-worker, flaky under concurrency. This class of
   * "only flaky in CI" case burns the most trust, so it is worth writing
   * longer.
   */
  await expect
    .poll(async () => chip.evaluate((el) => getComputedStyle(el).transform), {
      message: "chip 悬停应当抬起 1px",
    })
    .not.toBe(before.t);
  await expect
    .poll(async () => chip.evaluate((el) => getComputedStyle(el).backgroundColor), {
      message: "chip 悬停应当变底色",
    })
    .not.toBe(before.bg);

  const lens = page.locator('.oc-lens[aria-selected="false"]').first();
  await expect(lens).toBeVisible();
  const lensBefore = await lens.evaluate((el) => getComputedStyle(el).backgroundColor);
  await lens.hover();
  await expect
    .poll(async () => lens.evaluate((el) => getComputedStyle(el).backgroundColor), {
      message: "透镜悬停应当变底色",
    })
    .not.toBe(lensBefore);
});
