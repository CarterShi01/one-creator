import { expect, test } from "@playwright/test";
import { holderOf, lifecycleLensOf } from "../src/work-item-lifecycle.js";
import { parseUiActionCall } from "../../contract/ui-action.js";
import type { AgentEvent } from "../../contract/agent.js";
import { emptyAgentTurn, reduceEvent } from "../src/agent/runState.js";
/*
 * ── Panel 本地 bot 的 e2e 已随 ADR 0088 整体退役 ──────────────────────────────
 *
 * 删掉的是 9 个由 `mockBotRuns` 驱动的用例(Bot 导航/对象/筛选/证据四个动作、
 * 对象页 BotRun typed 上下文、预览确认写、创建 WorkItem、复杂任务拆分、
 * founder 穿透 infra-manager)+ 它们的 mock 脚手架。
 * 它们测的是**浏览器里那个本地编排器**,那套东西不存在了。
 *
 * ⚠️ **留下的覆盖缺口,写在这里而不是假装没有**:
 *   ① 「预览→确认→零写」这条写路本身还在(`/api/intent`、`/api/work-items`),
 *     但它此前只有 bot 驱动的 e2e;现在入口改成确定性表单,需要补一组新的 e2e。
 *   ② 中继那条路的 e2e 需要一个 `/api/agent/*` 的 mock,尚未写。
 *   两条都记在 ADR 0088 §6「后续动作」,别让它们在这里悄悄消失。
 */

test("WorkItem 生命周期只由业务执行状态派生", () => {
  expect(lifecycleLensOf({ execution_state: "awaiting-acceptance" } as never)).toBe("blocked");
  expect(holderOf({ execution_state: "awaiting-acceptance" } as never)).toBe("human");
  expect(lifecycleLensOf({ execution_state: "running" } as never)).toBe("working");
  expect(holderOf({ execution_state: "running" } as never)).toBe("system");
  expect(lifecycleLensOf({ execution_state: "unknown" } as never)).toBe("unknown");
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
  // 注意分层:本函数只校验**形状**,不查 NavKey 闭集 —— 闭集在 `actions/registry.ts`
  // 执行时查(见 ui-actions.spec.ts 的 navigationCases)。所以这里不能断言 records 为 null。
});

/**
 * 交互契约冒烟 —— 钉住 P0/P1/P2 里那些"看不见但一坏就很伤"的行为。
 *
 * 挑的都是**回归后不会有人立刻发现**的东西:
 * 假链接会静默地弹系统框、撤销 toast 少了只是"少一个提示"、
 * 深链坏掉要等到有人分享 URL 才暴露。这类问题只能靠断言守。
 */

test("收件箱默认使用列表,队列仍可显式选择", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "列表", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".oc-queue")).toHaveCount(0);

  await page.goto("/?mode=queue");
  await expect(page.getByRole("button", { name: "队列", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".oc-queue")).toBeVisible();
});

test("语义引用不是链接:kanban:// 渲染成复制按钮,不是 <a>", async ({ page }) => {
  await page.goto("/?mode=list");
  const semantic = page.locator('a[href^="kanban:"], a[href^="repo:"], a[href^="brain-mcp:"], a[href^="memory:"]');
  await expect(
    semantic,
    "浏览器打不开这些 scheme —— 渲染成 <a> 会让人点出一个系统级『找不到应用』弹框",
  ).toHaveCount(0);
  await expect(page.locator(".oc-ref-copy").first()).toBeVisible();
});

test("生命周期导航不复制真相:任务以 WorkItem 为主,历史只投权威索引,四索引归地图", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "收件箱" })).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".oc-rail-section").getByText("地图", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "目标", exact: true })).toBeVisible();

  await page.getByRole("button", { name: "任务" }).click();
  expect(page.url()).toContain("v=runs");
  await expect(page.getByRole("heading", { name: "任务" })).toBeVisible();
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

  // 历史是**模态**抽屉:关掉才能继续导航。这正是它降级为二级面的代价,也是它该付的代价 ——
  // 查证是一次离题的下钻,做完就回到主线。
  await page.getByRole("button", { name: "关闭历史记录" }).click();
  await expect(page.getByRole("dialog", { name: "历史记录" })).toBeHidden();

  await page.getByRole("navigation", { name: "主导航" }).getByRole("button", { name: /^目标/ }).click();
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

  // 影响压过紧迫度:critical/immediate 在前,high/soon 次之,缺维度的**不参与排序**、落组尾
  await expect(rows.nth(0)).toContainText("网关准入清单缓存失效");
  await expect(rows.nth(1)).toContainText("Context 编译链接入项目工作面");
  await expect(rows.nth(2)).toContainText("Panel 语义目录巡检");

  // 未知就以未知的样子出现,不被渲染成"最低优先级"
  await expect(rows.nth(2)).toContainText("未分级");
  await expect(rows.nth(0)).not.toContainText("未分级");

  // 列表只上决策维度;性质/意图/来源属于归档,留在详情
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

  // 默认档是「未收束」，不是「全部」—— 存量视图不该被已经了结的事撑满
  await expect(lenses.getByRole("button", { name: "未收束 4" })).toHaveAttribute("aria-pressed", "true");
  await expect(lenses.getByRole("button", { name: "阻塞 1" })).toBeVisible();
  await expect(lenses.getByRole("button", { name: "进行中 3" })).toBeVisible();
  await expect(lenses.getByRole("button", { name: "已完成 1" })).toBeVisible();
  // 0 的档禁用但不隐藏 —— "这一档今天是空的"本身就是信息
  await expect(lenses.getByRole("button", { name: "待启动 0" })).toBeDisabled();
  await expect(page.getByText("收口 Workflow 第二运行时")).toHaveCount(0);

  // 持球 chip 在未收束档下统计全部未终态
  await expect(holders.getByRole("button", { name: "等我 1" })).toBeVisible();
  await expect(holders.getByRole("button", { name: "系统 3" })).toBeVisible();

  await lenses.getByRole("button", { name: "阻塞 1" }).click();
  expect(page.url()).toContain("st=blocked");
  // 计数跟随主镜头:否则选了阻塞后持球 chip 仍显全量数,点下去却是空的
  await expect(holders.getByRole("button", { name: "系统 0" })).toBeDisabled();
  await holders.getByRole("button", { name: "等我 1" }).click();
  expect(page.url()).toContain("hold=human");

  await expect(page.getByText("Cockpit 切到 WorkItem 业务投影")).toBeVisible();
  await expect(page.getByText("Context 编译链接入项目工作面")).toHaveCount(0);

  await page.getByRole("button", { name: "清除" }).click();
  expect(page.url()).not.toContain("hold=");
  await lenses.getByRole("button", { name: "未收束 4" }).click();
  expect(page.url()).not.toContain("st=");
  await expect(page.getByText("Context 编译链接入项目工作面")).toBeVisible();
});

test("终态档没有持球者那一排,行上也不再摆决策维度", async ({ page }) => {
  await page.goto("/?v=runs&st=done");
  // 终态没有持球者 —— 整排禁用只会像坏了,直接不渲染
  await expect(page.getByLabel("持球者")).toHaveCount(0);
  const rows = page.locator("article.oc-run-row");
  await expect(rows).toHaveCount(1);
  await expect(rows.nth(0)).toContainText("收口 Workflow 第二运行时");
  // “已终止”盖了三种 state,所以终态行仍然要说清楚是哪一种
  await expect(rows.nth(0)).toContainText("已完成");
  // 影响/紧迫度/风险回答"该不该现在动它",对已了结的事没有输入
  await expect(rows.nth(0).getByLabel("工作项分类")).toHaveCount(0);
  await expect(rows.nth(0)).not.toContainText("未分级");
});

test("行上只留例外:系统推进退成图标,常态决策值不占对比度", async ({ page }) => {
  await page.goto("/?v=runs");
  const rows = page.getByRole("region", { name: "进行中" }).locator("article.oc-run-row");

  // 关键/立即 上行;中/正常/低 不上行(详情页仍是全量)
  const top = rows.nth(0);
  await expect(top).toContainText("关键");
  await expect(top).toContainText("立即");
  const migration = rows.nth(1);
  await expect(migration.getByLabel("工作项分类")).toHaveCount(0);

  // 只有「等我」出声;系统推进退成图标,语义留在 aria-label 里
  await expect(rows.nth(0).getByLabel("系统推进")).toBeVisible();
  await expect(rows.nth(0)).not.toContainText("系统推进");
});

test("消息与工作项互为指针:角标带作用域去收件箱,消息卡回工作项", async ({ page }) => {
  await page.goto("/?v=runs");
  const blocked = page.getByRole("region", { name: "阻塞" }).locator("article.oc-run-row").first();
  await expect(blocked).toContainText("Cockpit 切到 WorkItem 业务投影");
  await blocked.getByRole("button", { name: "查看指向此工作项的 3 条消息" }).click();

  expect(page.url()).toContain("v=home");
  expect(page.url()).toContain("wi=");
  // 运行页的坐标不跟着跑到收件箱去
  expect(page.url()).not.toContain("st=");
  expect(page.url()).not.toContain("hold=");
  await expect(page.getByText("只看指向工作项:Cockpit 切到 WorkItem 业务投影")).toBeVisible();

  // 作用域在最外层:两排 chip 的计数都跟着它走,否则数字对不上就没人信徽标
  await expect(page.getByRole("button", { name: "全部 3", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "基建 0" })).toBeDisabled();

  await page.getByRole("button", { name: "回到工作项:Cockpit 切到 WorkItem 业务投影" }).first().click();
  expect(page.url()).toContain("v=workitem");
  await expect(page.getByRole("heading", { name: "Cockpit 切到 WorkItem 业务投影" })).toBeVisible();
});

test("落点靠 ref 精确相等推出,撞不上就不连", async ({ page }) => {
  await page.goto("/");
  // 313 属于另一个严格 Work Unit —— 精确连到它自己的 WorkItem，不得误连当前项
  const otherUnit = page.locator("article.oc-card").filter({ hasText: "卡 313" }).first();
  await expect(otherUnit).toBeVisible();
  await expect(otherUnit.getByRole("button", { name: "回到工作项:Cockpit 切到 WorkItem 业务投影" })).toHaveCount(0);
  await expect(otherUnit.getByRole("button", { name: "回到工作项:网关准入清单缓存失效" })).toHaveCount(1);

  const linked = page.locator("article.oc-card").filter({ hasText: "触发硬门" }).first();
  await expect(linked.getByRole("button", { name: "回到工作项:Cockpit 切到 WorkItem 业务投影" })).toHaveCount(1);
});

test("triage 不改变工作项状态,角标数与点进去看到的条数一致", async ({ page }) => {
  await page.goto("/?v=home&wi=wi_fixture_projection");
  await expect(page.locator("article.oc-card")).toHaveCount(3);
  // 定向查询绕过分诊:收起一条后条数不变,角标才不会跟列表打架
  await page.getByRole("button", { name: "收起" }).first().click();
  await expect(page.locator("article.oc-card")).toHaveCount(3);

  await page.goto("/?v=runs");
  // 消息是事件、状态是属性:收起消息不把工作项从「阻塞 × 等我」挪走
  await expect(page.getByRole("group", { name: "生命周期" })
    .getByRole("button", { name: "阻塞 1" })).toBeVisible();
  await expect(page.getByLabel("持球者").getByRole("button", { name: "等我 1" })).toBeVisible();
  const blocked = page.getByRole("region", { name: "阻塞" });
  await expect(blocked).toContainText("Cockpit 切到 WorkItem 业务投影");
  await expect(blocked.getByRole("button", { name: "查看指向此工作项的 3 条消息" })).toBeVisible();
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
  await expect(page.getByRole("navigation", { name: "主导航" }).getByRole("button", { name: /^任务/ }))
    .toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("region", { name: "工作项目标" })).toContainText("业务改变");
  await expect(page.getByRole("region", { name: "成功判据" })).toContainText("WorkItem 是业务主对象");
  await expect(page.getByRole("region", { name: "约束", exact: true })).toContainText("第二套本地执行 authority");
  await expect(page.getByRole("region", { name: "执行摘要" })).toContainText("全部 4");
  await expect(page.getByRole("region", { name: "Context 与正式产物" })).toContainText("WorkItem Context");
  await expect(page.getByRole("region", { name: "Card 执行边界" })).toContainText("Backlog");
  await expect(page.getByRole("region", { name: "执行子图" }).locator(".oc-cardgraph-node")).toHaveCount(4);
  await expect(page.getByText(/A2A Task|Attempt|Backend 执行细节/)).toHaveCount(0);

  await page.getByRole("button", { name: "任务列表" }).first().click();
  expect(page.url()).toContain("v=runs");
  await expect(page.getByRole("heading", { name: "任务" })).toBeVisible();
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
  await expect(page.getByRole("heading", { name: "运行详情" })).toBeVisible();
  await expect(page.getByText("这条运行不在当前活跃投影中")).toBeVisible();
  await expect(page.getByText(/不会用旧会话补出状态/)).toBeVisible();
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

  // 开对象页 → URL 变 → 后退回原来的目录镜头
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
 * ★ 配额只读 —— 这条是**治理性质**的断言,不是 UI 偏好。
 *
 * 错配度 = |实际份额 − budget| 是 project-learner 被考核的产出;如果面板上能改 budget,
 * 就能通过调配额让错配自动消失(Goodhart)。ADR 0073 裁决 D → 0076 搬到领域。
 * 这类约束只能靠断言守 —— "顺手加个输入框"不会有任何编译错误。
 */
test("目标频道无任何编辑控件(配额不得被被测者修改)", async ({ page }) => {
  await page.goto("/?v=goals");
  const section = page.locator("section").first();
  await expect(section.locator("input, textarea, select"), "配额是控制器,不是数据").toHaveCount(0);
});

/**
 * 一等对象必须在**折叠态**就看得见(ADR 0076 裁决 C)。
 *
 * `docs/design/opc-cockpit.md` §7 在 2026-06 写下"代码里要先有这些名字,否则前端会退化成
 * 系统监控面板",而这句预言在 2026-07 的四频道重构里真的应验过一次。
 * 要点开才看得见的名字等于没有名字 —— 所以这条断言盯的是**默认可见**,不是"存在于 DOM"。
 */
test("一等对象在折叠态就可见,且无底座的域标黄", async ({ page }) => {
  await page.goto("/?v=goals");
  const venture = page.locator("article").filter({ hasText: "创业变现" }).first();
  await expect(venture.getByText("Opportunity", { exact: true })).toBeVisible();
  await expect(venture.getByRole("button", { expanded: false }), "而且它还是折叠着的").toBeVisible();

  // 声明了名字却没有项目在做 —— 这本身是一张 gap 卡,不能静悄悄
  const network = page.locator("article").filter({ hasText: "人脉渠道" }).first();
  await expect(network.getByText("Touchpoint", { exact: true })).toBeVisible();
  await expect(network.getByText("⚠ 只有名字,没有底座")).toBeVisible();
});

test("领域展开进 URL:两个海拔可深链、可后退", async ({ page }) => {
  await page.goto("/?v=goals");
  // 折叠态只回答"这块健不健康",目标是展开才看得到的下一层
  const tile = page.locator("article").filter({ hasText: "创业变现" }).first();
  await expect(tile).toBeVisible();
  await tile.getByRole("button", { expanded: false }).click();
  expect(page.url()).toContain("area=venture");
  await expect(tile.getByText("拿到 3 个外部真实用户"), "展开后该域的目标必须出现").toBeVisible();

  await page.goBack();
  await expect(tile.getByRole("button", { expanded: false })).toBeVisible();
});

/**
 * 甲板主切分 = 可行动性。这条盯的不是"有个筛选器",是**两道镜头串联后计数不能擒谎**
 * —— 选了"等我拍板"后来源 chip 若仍显全量数,点下去却是空的;徽标一旦对不上,人就不再信它。
 */
test("甲板按可行动性切分,且次级筛选的计数跟随主镜头", async ({ page }) => {
  await page.goto("/?mode=list");
  const decide = page.getByRole("button", { name: /等我拍板/ });
  await expect(decide).toBeVisible();

  const before = await page.locator("article.oc-card").count();
  await decide.click();
  expect(page.url()).toContain("act=decide");
  const after = await page.locator("article.oc-card").count();
  expect(after, "筛完应该变少(fixture 里有无按钮的知情类消息)").toBeLessThan(before);

  // 来源 chip 的计数必须是"主镜头之内"的数
  const digest = page.getByRole("button", { name: /^早报/ });
  const n = Number((await digest.innerText()).replace(/\D+/g, "") || "0");
  expect(n, "主镜头选了拍板后,早报(纯知情)应当一条不剩").toBe(0);
});

/**
 * 基建第三镜头「哪张牌不在手」—— 前两个镜头回答"我有什么",它回答"我缺什么"。
 * 缺口那一面在存量视图里只能靠人自己在几十行里找 —— 没人在找的东西等于不存在。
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
  // 定位要精确到主题按钮:它旁边的密度按钮 aria-label 也以"当前…"开头,
  // 用宽泛的 /切换|当前/ + first() 会点中密度,测试于是无声地测了另一个东西。
  await page.getByRole("button", { name: /切到深色|切到浅色|跟随系统/ }).click();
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
  await expect(pop.getByText("数据源")).toBeVisible();
  await expect(pop.getByRole("button", { name: "立即重取" })).toBeVisible();
});

/**
 * 可点性 —— Tailwind v4 的 Preflight 把 `button` 的 cursor 重置成了 `default`。
 * 这条断言存在的理由:升级 Tailwind 时这类 Preflight 变更**不会有任何编译错误**,
 * 它只是让整屏的东西悄悄变得"摸上去没反应",而没人会为此提 bug —— 只会觉得"这前端有点low"。
 */
test("能点的东西必须是手型光标", async ({ page }) => {
  // 分段控件只在甲板上,面筛选与透镜只在团队门户 —— 两页各查各的,别用一页去找另一页的件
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

  // 取一个**没被选中且没禁用**的:选中态与禁用态的悬停规则是另一套
  const chip = page.locator('.oc-chip[aria-pressed="false"]:not(:disabled)').first();
  await expect(chip).toBeVisible();
  const before = await chip.evaluate((el) => {
    const cs = getComputedStyle(el);
    return { t: cs.transform, bg: cs.backgroundColor };
  });

  await chip.hover();
  /*
   * 用轮询而不是 hover 完立刻读 —— 悬停样式带 120ms 过渡,机器一忙(8 个 worker 并行)
   * 这一帧还没跑,读到的就还是初始值。实测:单 worker 稳过、并发时随机红。
   * 这类"只在 CI 上偶尔红"的用例最消耗信任,宁可写长一点。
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
