import { test, expect } from "@playwright/test";

/**
 * 六列看板 + Card 执行图。
 *
 * 守的是「**如实呈现**」这一层,不是像素:
 *   · 六列齐全且**空列也在**(板的形状不随数据跳动,人才能用位置记忆扫板);
 *   · triage / todo 各自成列(它们曾被归并进 ready,归并会让「未分诊」与「已就绪」分不开);
 *   · 截断必须**看得见**(只显示前 N 张却让人以为是全部,是看板最容易骗人的方式);
 *   · 图库懒加载(不进看板就不该付那 400KB)。
 *
 * ★ 2026-08-02:运行页的看板改成**按 WorkItem 切分**。
 *   ⚠️ 这是对 ADR 0083 §6 的**修订**(§6 把项目板派给运行页、把子图派给详情页),
 *      依据是创始人的显式裁定 —— 见 one-creator ADR 0087。别拿 §6 来论证它。
 *   随之而来的守卫,都是"别把 X 说成 Y"这一类:
 *     · 筛选两排在**两个分辨率下都在** —— 它们曾被看板的 early return 整排吃掉;
 *     · 没有执行图的工作项要**说出原因**,且**不断言**是哪一种原因;
 *     · 不在任何工作项子图里的卡要**单独列出**且不可点(端点认不出它们,点了必然 404);
 *     · 切不动的时候(partner 没有 root_card)要**退回项目板**,不是给 N 个灰盒子。
 */

const RUNS = "/?v=runs";
/**
 * 每块板的可及名字是**工作项标题**,不是项目 slug —— N 块板不能共用一个地标名。
 * `exact` 是必需的:外层还有个 `工作项看板 <同名>` 的区域,而 `name` 默认是子串匹配。
 */
const boardOf = (page: import("@playwright/test").Page, title: string) =>
  page.getByRole("region", { name: `看板 ${title}`, exact: true });
const WI = "Cockpit 切到 WorkItem 业务投影";

test("任务页可在工作项与看板两个分辨率之间切换", async ({ page }) => {
  await page.goto(RUNS);
  const toBoard = page.getByRole("button", { name: "看板" });
  await expect(toBoard).toBeVisible();
  await toBoard.click();
  await expect(boardOf(page, WI)).toBeVisible();
  // 切换是同一批活的不同分辨率 → 走 replace,不该往后退栈里塞一层
  await expect(page).toHaveURL(/bv=board/);
  // exact:页面上还有「新建工作项」主按钮,模糊匹配会同时命中两个
  await page.getByRole("button", { name: "工作项", exact: true }).click();
  await expect(page).not.toHaveURL(/bv=board/);
});

test("每块板的可及名字唯一,不是 N 个同名地标", async ({ page }) => {
  // 回归守卫:板一度全叫「看板 one-creator」(项目 slug),屏幕阅读器拿到 N 个同名地标
  // —— 与 ac21190 修掉的「重复地标」是同一个毛病。
  await page.goto(`${RUNS}&bv=board`);
  const names = await page.getByRole("region", { name: /^看板 / })
    .evaluateAll((els) => els.map((el) => el.getAttribute("aria-label")));
  expect(names.length).toBeGreaterThan(1);
  expect(new Set(names).size).toBe(names.length);
});

test("两排筛选在看板分辨率下**不消失**", async ({ page }) => {
  // 回归守卫:看板曾经是一段 early return,把生命周期与持球者两排整个吃掉,
  // 于是"切到看板"看起来像"筛选功能被删了"。
  await page.goto(`${RUNS}&bv=board`);
  await expect(page.getByRole("group", { name: "生命周期" })).toBeVisible();
  await expect(page.getByLabel("持球者")).toBeVisible();
});

test("看板按工作项分块,筛选收窄时板数跟着变", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  const boards = page.getByRole("region", { name: /^工作项看板 / });
  expect(await boards.count()).toBeGreaterThan(1);

  await page.getByRole("group", { name: "生命周期" }).getByRole("button", { name: "阻塞 1" }).click();
  await expect(page).toHaveURL(/st=blocked/);
  // 仍在看板分辨率 —— 改筛选不该把人踢回列表
  await expect(page).toHaveURL(/bv=board/);
  await expect(boards).toHaveCount(1);
});

test("看板六列齐全,空列照样占位", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  const board = boardOf(page, WI);
  await expect(board).toBeVisible();
  for (const label of ["待分诊", "待办", "就绪", "进行中", "阻塞", "完成"]) {
    await expect(board.getByText(label, { exact: true })).toBeVisible();
  }
  // 六列 = 六个列容器,一个都不能因为空而消失
  await expect(board.locator(".oc-board-col")).toHaveCount(6);
});

test("triage 与 todo 是独立列,没有被归并进就绪", async ({ page }) => {
  // 列映射现在由前端 `boardFromGraph` 做,所以这条守卫必须落在**子图来源**的卡上
  await page.goto(`${RUNS}&bv=board`);
  const board = boardOf(page, "网关准入清单缓存失效");
  await expect(board.getByText("待分诊的上游卡")).toBeVisible();
  await expect(board.getByText("排期中的上游卡")).toBeVisible();
});

test("被截断的列必须显式告知人板不完整", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  // 图截断 ⇒ 六列全部标截断:缺的卡可能落在任何一列,只标一列会让另外五列看起来是完整的
  await expect(page.getByText(/还有更多未显示/).first()).toBeVisible();
});

test("卡上带 run 时显示 run 号(写动作的守卫参数来源)", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  await expect(page.getByText("run 9012")).toBeVisible();
});

test("看板上的卡可点开,并进得去卡详情抽屉", async ({ page }) => {
  // 回归守卫:Shell 曾漏传 onOpenBoardCard,于是每张卡都是 disabled ——
  // 四动作闭集从运行页整个够不到。
  await page.goto(`${RUNS}&bv=board`);
  await expect(page.locator(".oc-board-card[disabled]")).toHaveCount(0);
  await page.locator(".oc-board-card").first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("后退再前进不会凭空弹出上次点的卡", async ({ page }) => {
  /*
   * 回归守卫:`boardCard` 住在**从不卸载**的 Shell 里,只把渲染挂在 v=runs 上不够。
   * 抽屉是 aria-modal,开着时连左栏都点不动 —— 所以人唯一的出路就是浏览器后退,
   * 这条路必须干净。
   */
  await page.goto("/?v=cron");
  const nav = page.getByRole("navigation", { name: "主导航" });
  await nav.getByRole("button", { name: /^任务/ }).click();
  await page.getByRole("button", { name: "看板" }).click();
  await page.locator(".oc-board-card").first().click();
  await expect(page.getByRole("dialog")).toBeVisible();

  await page.goBack();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.goForward();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("没有执行图的工作项说出原因,且不断言是哪一种", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  // 空板会被读成"这个活没有卡";这里必须是"我圈不出它的卡",两件事天差地别
  const gap = page.getByText(/快照里没有这个工作项的执行图/).first();
  await expect(gap).toBeVisible();
  // 20 张图的上限**不带任何标志**,所以前端分不出"不成图"还是"被上限截在外面";
  // 写死其中一个 = 把猜测说成事实
  await expect(page.getByText(/这两种从这里分不出来/).first()).toBeVisible();
});

test("不属于任何工作项的卡单独列出,且不可点", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  const orphan = page.getByRole("region", { name: /^未归属工作项的卡 / });
  await expect(orphan).toBeVisible();
  // 这两张卡在项目板上但不在任何工作项子图里 —— 按工作项切板后它们会整个消失,
  // 静默丢掉就是把"有"显示成"没有"
  await expect(orphan.getByText("新需求待分诊")).toBeVisible();
  await expect(orphan.getByText("排期中的清理")).toBeVisible();
  // 不可点是结构性的:卡详情端点只认得出现在某张子图里的卡
  await expect(orphan.locator("button")).toHaveCount(0);
  // fixture 里有一张 truncated 的图 ⇒ 归属算不准,措辞必须软化,不能断言"不属于任何工作项"
  await expect(orphan.getByText(/归属算不准/)).toBeVisible();
});

test("WorkItem 详情可下钻到自己的看板,返回时作用域不残留", async ({ page }) => {
  await page.goto("/?v=workitem&workitem=wi_fixture_projection");
  await page.getByRole("button", { name: "在看板中查看" }).click();
  await expect(page).toHaveURL(/bv=board/);
  await expect(page).toHaveURL(/wib=wi_fixture_projection/);
  // 作用域是最外层预筛,不是一道镜头 —— 只剩这一个工作项的板
  await expect(page.getByRole("region", { name: /^工作项看板 / })).toHaveCount(1);
  await expect(page.getByText(/只看工作项/)).toBeVisible();

  // 切回列表分辨率:`wib` 必须一起清掉,否则列表顶上会挂一条它根本没在执行的筛选
  await page.getByRole("button", { name: "工作项", exact: true }).click();
  await expect(page).not.toHaveURL(/wib=/);
  await expect(page.getByText(/只看工作项/)).toHaveCount(0);
});

test("独占板走精确路径,项目板上的活标出「子图近似」", async ({ page }) => {
  /*
   * ADR 0087 修订之后有**两条**路,UI 必须分得出:
   *   · 独占板(板名 == WorkItem id)→ 板上的卡就是它的卡,六列即精确答案;
   *   · 还挂在项目板上的存量活 → 只能靠执行子图近似圈卡(只含 root 的祖先)。
   * 近似当精确用,人会照着一份可能缺卡的板做决定 —— 而两者长得一模一样,不标就分不出。
   */
  // 未收束档里全是存量活 → 每块板都该带「子图近似」
  await page.goto(`${RUNS}&bv=board`);
  const approx = page.getByRole("region", { name: /^工作项看板 / }).filter({ hasText: "子图近似" });
  expect(await approx.count()).toBeGreaterThan(0);

  // 已完成档里那个活独占自己的板 → 精确路径,**不带**近似标
  await page.goto(`${RUNS}&bv=board&st=done`);
  const exact = page.getByRole("region", { name: /^工作项看板 / });
  await expect(exact).toHaveCount(1);
  await expect(exact.getByText("子图近似")).toHaveCount(0);
  // 板上的卡直接来自 boards_detail,不经子图。
  // 锁到 `.oc-board-card`:root card 的标题与 WorkItem 同名(bind_root 就是拿标题建的卡),
  // 不锁的话会同时命中区块标题。
  await expect(exact.locator(".oc-board-card", { hasText: "收口 Workflow 第二运行时" })).toBeVisible();
  await expect(exact.locator(".oc-board-card", { hasText: "补 workflow 回归用例" })).toBeVisible();
});

test("独占板的卡不会被算进「未归属」", async ({ page }) => {
  // 板名即归属,整块板都有主 —— 不该再出现在未归属清单里
  await page.goto(`${RUNS}&bv=board`);
  const orphan = page.getByRole("region", { name: /^未归属工作项的卡 / });
  await expect(orphan.getByText("收口 Workflow 第二运行时")).toHaveCount(0);
});

test("图库懒加载:不进图就不请求 cytoscape", async ({ page }) => {
  const chunks: string[] = [];
  page.on("request", (req) => {
    if (/cytoscape/i.test(req.url())) chunks.push(req.url());
  });
  await page.goto(`${RUNS}&bv=board`);
  await expect(boardOf(page, WI)).toBeVisible();
  expect(chunks).toHaveLength(0);
});

test("执行子图渲染出画布与图例", async ({ page }) => {
  await page.goto("/?v=run&run=one-creator%3A318");
  await expect(page.getByRole("heading", { name: "运行详情" })).toBeVisible();
  const graph = page.getByRole("region", { name: "执行子图" });
  await expect(graph.getByLabel("执行子图画布")).toBeVisible();
  // 图例把状态色说清楚 —— 没有图例的彩色节点等于没有信息
  await expect(graph.getByText("跨角色交接", { exact: false })).toBeVisible();
});

test("定时任务是一级频道,列表只出元数据、正文按需", async ({ page }) => {
  await page.goto("/?v=cron");
  await expect(page.getByRole("heading", { name: "定时" })).toBeVisible();
  const cron = page.getByRole("region", { name: "定时任务" });
  await expect(cron).toBeVisible();
  await expect(cron.getByText("每日反刍")).toBeVisible();
  // 停用的 job **不隐藏** ——「我以为它还在跑」是最贵的那类误解
  await expect(cron.getByText("笔记备份")).toBeVisible();
  await expect(cron.getByText("已停用")).toBeVisible();
  // 列表层只有元数据:正文(prompt/script)不进快照,点开才按需拉。
  await expect(cron.getByText(/列表是快照投影/)).toBeVisible();
  // 任务名是进详情的入口 —— 没有它,正文与运行历史就没有出口。
  await expect(cron.getByRole("button", { name: "每日反刍" })).toBeVisible();
});

test("定时任务已从基础设施频道移出(两个问句不混在一页)", async ({ page }) => {
  await page.goto("/?v=map&kind=infra");
  await expect(page.getByRole("heading", { name: "基础设施" })).toBeVisible();
  await expect(page.getByRole("region", { name: "定时任务" })).toHaveCount(0);
});
