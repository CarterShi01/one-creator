import { test, expect } from "@playwright/test";

/**
 * The six-column board plus the card execution graph.
 *
 * Guards truthful presentation, not pixels: all six columns present with
 * empty ones included, so the board's shape does not jump around with the
 * data and a person can scan it by spatial memory; triage and todo each
 * stay their own column, since folding them into ready would make
 * "untriaged" and "ready" indistinguishable; truncation must be visible,
 * since silently showing only the first N cards while implying the whole
 * set is the easiest way for a board to lie; and the graph library loads
 * lazily, since its weight should not be paid unless the board is actually opened.
 *
 * The run page's board was changed to be sliced per WorkItem, revising an
 * earlier decision that assigned the project board to the run page and the
 * subgraph to the detail page, per an explicit founder ruling — do not cite
 * that earlier decision to argue against this one. The guards that follow
 * from it are all variations on "do not present X as Y": both filter rows
 * must exist under both resolutions, since they used to be swallowed whole
 * by the board's early return; a work item with no execution graph must
 * state a reason, without asserting which specific reason; a dedicated
 * work-unit board attributes by the whole board, and must not misreport a
 * same-board card outside the root subgraph as unattributed; and when
 * slicing is not possible (a partner has no root_card), it must fall back
 * to the project board, not N grayed-out boxes.
 */

const RUNS = "/?v=runs";
/**
 * A board's accessible name is the work item's title, not the project's
 * slug — N boards cannot share one landmark name. Exact matching is
 * required: an outer region carries a similarly-prefixed name, and name
 * matching defaults to substring.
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
  // switching is a different resolution of the same work, so it replaces
  // history rather than pushing a new entry
  await expect(page).toHaveURL(/bv=board/);
  // exact: the page also has a "new work item" primary button, and a
  // loose match would hit both
  await page.getByRole("button", { name: "工作项", exact: true }).click();
  await expect(page).not.toHaveURL(/bv=board/);
});

test("每块板的可及名字唯一,不是 N 个同名地标", async ({ page }) => {
  // regression guard: boards used to all share the project slug as their
  // name, giving a screen reader N identically-named landmarks — the same
  // bug as a previously fixed duplicate-landmark issue
  await page.goto(`${RUNS}&bv=board`);
  const names = await page.getByRole("region", { name: /^看板 / })
    .evaluateAll((els) => els.map((el) => el.getAttribute("aria-label")));
  expect(names.length).toBeGreaterThan(1);
  expect(new Set(names).size).toBe(names.length);
});

test("两排筛选在看板分辨率下**不消失**", async ({ page }) => {
  // regression guard: the board used to be an early return that swallowed
  // both the lifecycle and ball-holder filter rows whole, making switching
  // to the board look like filtering had been removed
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
  // still in the board resolution — changing a filter should not kick a
  // person back to the list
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
  // six columns means six column containers, none of which may disappear
  // just because it is empty
  await expect(board.locator(".oc-board-col")).toHaveCount(6);
});

test("triage 与 todo 是独立列,没有被归并进就绪", async ({ page }) => {
  // the status-to-column mapping is now a frontend concern, so this guard
  // must target a card sourced from the subgraph
  await page.goto(`${RUNS}&bv=board`);
  const board = boardOf(page, "网关准入清单缓存失效");
  await expect(board.getByText("待分诊的上游卡")).toBeVisible();
  await expect(board.getByText("排期中的上游卡")).toBeVisible();
});

test("被截断的列必须显式告知人板不完整", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  // a truncated graph marks all six columns as truncated: a missing card
  // could land in any of them, and marking only one would make the other
  // five look complete
  await expect(page.getByText(/还有更多未显示/).first()).toBeVisible();
});

test("卡上带 run 时显示 run 号(写动作的守卫参数来源)", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  await expect(page.getByText("run 9012")).toBeVisible();
});

test("看板上的卡可点开,并进得去卡详情抽屉", async ({ page }) => {
  // regression guard: the shell used to forget to pass the open-card
  // callback, leaving every card disabled — the whole closed set of card
  // actions was unreachable from the run page
  await page.goto(`${RUNS}&bv=board`);
  await expect(page.locator(".oc-board-card[disabled]")).toHaveCount(0);
  await page.locator(".oc-board-card").first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("后退再前进不会凭空弹出上次点的卡", async ({ page }) => {
  /*
   * regression guard: the opened board card's state lives in the
   * never-unmounting shell, so gating render on the run view alone is not
   * enough. The drawer is aria-modal, blocking even the left column while
   * open, so a person's only way out is browser back — that path must be clean.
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
  // an empty board would read as "this work has no cards"; here it must
  // read as "the cards for it could not be enclosed" — very different claims
  const gap = page.getByText(/快照里没有这个工作项的执行图/).first();
  await expect(gap).toBeVisible();
  // the cap on graphs sent per snapshot carries no flag, so the frontend
  // cannot tell "never formed a graph" from "excluded by the cap";
  // hardcoding one would state a guess as fact
  await expect(page.getByText(/这两种从这里分不出来/).first()).toBeVisible();
});

test("Work Unit 板整板归属,不再把同板旁支误报成未归属", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  const orphan = page.getByRole("region", { name: /^未归属工作项的卡 / });
  await expect(orphan).toHaveCount(0);
  const exact = boardOf(page, WI);
  await expect(exact.getByText("新需求待分诊")).toBeVisible();
  await expect(exact.getByText("排期中的清理")).toBeVisible();
});

test("WorkItem 详情可下钻到自己的看板,返回时作用域不残留", async ({ page }) => {
  await page.goto("/?v=workitem&workitem=wi_fixture_projection");
  await page.getByRole("button", { name: "在看板中查看" }).click();
  await expect(page).toHaveURL(/bv=board/);
  await expect(page).toHaveURL(/wib=wi_fixture_projection/);
  // scope is the outermost pre-filter, not a lens — only this one work
  // item's board remains
  await expect(page.getByRole("region", { name: /^工作项看板 / })).toHaveCount(1);
  await expect(page.getByText(/只看工作项/)).toBeVisible();

  // switching back to the list resolution must also clear the board-scope
  // param, or the list would show a filter banner it is not actually
  // applying
  await page.getByRole("button", { name: "工作项", exact: true }).click();
  await expect(page).not.toHaveURL(/wib=/);
  await expect(page.getByText(/只看工作项/)).toHaveCount(0);
});

test("完整板走精确路径,板详情缺失时标出「子图近似」", async ({ page }) => {
  /*
   * after the cutover, every piece of work has its own dedicated board, but
   * there are still two read paths: full board detail available, making
   * the six columns the precise answer, or board detail unavailable,
   * leaving only the root execution subgraph to approximate the enclosed
   * cards (root's ancestors only). Treating the approximation as precise
   * would let a person decide from a board that may be missing cards — and
   * the two look identical unless marked.
   */
  // the fixture deliberately withholds full board detail for some work,
  // so the subgraph-approximation marker must appear
  await page.goto(`${RUNS}&bv=board`);
  const approx = page.getByRole("region", { name: /^工作项看板 / }).filter({ hasText: "子图近似" });
  expect(await approx.count()).toBeGreaterThan(0);

  // the completed tab has full board detail available — the precise
  // path, carrying no approximation marker
  await page.goto(`${RUNS}&bv=board&st=done`);
  const exact = page.getByRole("region", { name: /^工作项看板 / });
  await expect(exact).toHaveCount(1);
  await expect(exact.getByText("子图近似")).toHaveCount(0);
  // cards on the board come directly from board detail, not the subgraph.
  // scoped to the card class: the root card's title matches the work
  // item's own title, and without scoping the locator would also match the
  // section heading
  await expect(exact.locator(".oc-board-card", { hasText: "收口 Workflow 第二运行时" })).toBeVisible();
  await expect(exact.locator(".oc-board-card", { hasText: "补 workflow 回归用例" })).toBeVisible();
});

test("Work Unit 板的卡不会被算进「未归属」", async ({ page }) => {
  // the dedicated board is itself the attribution — the whole board has
  // an owner and must not reappear in the unattributed list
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
  await page.goto("/?v=run&run=one-creator%2Fwi_fixture_projection-cockpit%3A318");
  await expect(page.getByRole("heading", { name: "运行详情" })).toBeVisible();
  const graph = page.getByRole("region", { name: "执行子图" });
  await expect(graph.getByLabel("执行子图画布")).toBeVisible();
  // the legend spells out what each status color means — a colored node
  // with no legend carries no information
  await expect(graph.getByText("跨角色交接", { exact: false })).toBeVisible();
});

test("定时任务是一级频道,列表只出元数据、正文按需", async ({ page }) => {
  await page.goto("/?v=cron");
  await expect(page.getByRole("heading", { name: "定时" })).toBeVisible();
  const cron = page.getByRole("region", { name: "定时任务" });
  await expect(cron).toBeVisible();
  await expect(cron.getByText("每日反刍")).toBeVisible();
  // a disabled job is not hidden — "I thought it was still running" is
  // the most expensive kind of misunderstanding
  await expect(cron.getByText("笔记备份")).toBeVisible();
  await expect(cron.getByText("已停用")).toBeVisible();
  // the list layer carries metadata only — bodies (prompt/script) never
  // enter the snapshot, fetched on demand only when opened
  await expect(cron.getByText(/列表是快照投影/)).toBeVisible();
  // the job name is the entry point into detail — without it, the body
  // and run history have no way in
  await expect(cron.getByRole("button", { name: "每日反刍" })).toBeVisible();
});

test("定时任务已从基础设施频道移出(两个问句不混在一页)", async ({ page }) => {
  await page.goto("/?v=map&kind=infra");
  await expect(page.getByRole("heading", { name: "基础设施" })).toBeVisible();
  await expect(page.getByRole("region", { name: "定时任务" })).toHaveCount(0);
});
