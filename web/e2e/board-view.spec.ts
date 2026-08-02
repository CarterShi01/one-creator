import { test, expect } from "@playwright/test";

/**
 * 六列看板 + Card 执行图(ADR 0083)。
 *
 * 守的是「**如实呈现**」这一层,不是像素:
 *   · 六列齐全且**空列也在**(板的形状不随数据跳动,人才能用位置记忆扫板);
 *   · triage / todo 各自成列(它们曾被归并进 ready,归并会让「未分诊」与「已就绪」分不开);
 *   · 截断必须**看得见**(只显示前 N 张却让人以为是全部,是看板最容易骗人的方式);
 *   · 图库懒加载(不进看板就不该付那 400KB)。
 */

const RUNS = "/?v=runs";

test("任务页可在工作项与看板两个分辨率之间切换", async ({ page }) => {
  await page.goto(RUNS);
  const toBoard = page.getByRole("button", { name: "看板" });
  await expect(toBoard).toBeVisible();
  await toBoard.click();
  await expect(page.getByRole("region", { name: /^看板 / })).toBeVisible();
  // 切换是同一批活的不同分辨率 → 走 replace,不该往后退栈里塞一层
  await expect(page).toHaveURL(/bv=board/);
  // exact:页面上还有「新建工作项」主按钮,模糊匹配会同时命中两个
  await page.getByRole("button", { name: "工作项", exact: true }).click();
  await expect(page).not.toHaveURL(/bv=board/);
});

test("看板六列齐全,空列照样占位", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  const board = page.getByRole("region", { name: /^看板 / });
  await expect(board).toBeVisible();
  for (const label of ["待分诊", "待办", "就绪", "进行中", "阻塞", "完成"]) {
    await expect(board.getByText(label, { exact: true })).toBeVisible();
  }
  // 六列 = 六个列容器,一个都不能因为空而消失
  await expect(board.locator(".oc-board-col")).toHaveCount(6);
});

test("triage 与 todo 是独立列,没有被归并进就绪", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  const board = page.getByRole("region", { name: /^看板 / });
  await expect(board.getByText("新需求待分诊")).toBeVisible();
  await expect(board.getByText("排期中的清理")).toBeVisible();
});

test("被截断的列必须显式告知人板不完整", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  const board = page.getByRole("region", { name: /^看板 / });
  await expect(board.getByText(/还有更多未显示/)).toBeVisible();
});

test("卡上带 run 时显示 run 号(写动作的守卫参数来源)", async ({ page }) => {
  await page.goto(`${RUNS}&bv=board`);
  const board = page.getByRole("region", { name: /^看板 / });
  await expect(board.getByText("run 9012")).toBeVisible();
});

test("图库懒加载:不进图就不请求 cytoscape", async ({ page }) => {
  const chunks: string[] = [];
  page.on("request", (req) => {
    if (/cytoscape/i.test(req.url())) chunks.push(req.url());
  });
  await page.goto(`${RUNS}&bv=board`);
  await expect(page.getByRole("region", { name: /^看板 / })).toBeVisible();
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
