import { expect, test } from "@playwright/test";

/**
 * 断点冒烟 —— 钉死 P0-1 那个 bug 永不复发。
 *
 * ## 那个 bug 长什么样(2026-07-26 实测)
 * 视口 916px(< 980 断点)时:
 *   · `.oc-layout` 只声明了一行显式行 → 主区掉进隐式第二行,第一行被压成 0px;
 *   · `.oc-rail` 的 `position:sticky` + `min-height:calc(100vh-52px)` 在窄屏没被重置
 *     (因为那条媒体查询写在它**前面**,同优先级下后写的赢);
 *   · 于是左栏脱出那个 0px 行浮起来,变成一块 100vw × (100vh-52px) 的**不透明面板**,
 *     把整个消息甲板严丝合缝盖住。人看到的是一整屏空白。
 *
 * 所以断言不是"截图像不像",是**两个盒子不许重叠**——那才是 bug 的本体。
 * 截图对比放在 visual.spec.ts,两者分工:这里管结构,那里管观感。
 */

/** 覆盖断点两侧各一档,以及几种真实会遇到的窗口宽度。 */
const WIDTHS = [
  1512, // 外接大屏
  1280, // 常见笔记本
  1100,
  1024, // iPad 横向
  981, // 断点上沿
  980, // 断点本身
  979, // 断点下沿 —— 一切开始出错的地方
  916, // 实测出 bug 的那个宽度(VS Code 里侧开一个面板就是这个数)
  768,
  480, // 手机
] as const;

for (const width of WIDTHS) {
  test(`布局在 ${width}px 不塌:左栏与主区不重叠、无横向溢出`, async ({ page }) => {
    await page.setViewportSize({ width, height: 860 });
    await page.goto("/");

    const rail = page.locator(".oc-rail");
    const main = page.locator(".oc-main");
    await expect(rail).toBeVisible();
    await expect(main).toBeVisible();

    const railBox = await rail.boundingBox();
    const mainBox = await main.boundingBox();
    expect(railBox, "左栏必须有实际尺寸").not.toBeNull();
    expect(mainBox, "主区必须有实际尺寸").not.toBeNull();

    // 两个盒子的矩形不许相交(允许 1px 的亚像素误差)
    const overlaps =
      railBox!.x < mainBox!.x + mainBox!.width - 1 &&
      railBox!.x + railBox!.width - 1 > mainBox!.x &&
      railBox!.y < mainBox!.y + mainBox!.height - 1 &&
      railBox!.y + railBox!.height - 1 > mainBox!.y;
    expect(overlaps, `${width}px:左栏盖住了主区(P0-1 回归)`).toBe(false);

    // 主区必须真的有内容上屏 —— 不重叠但高度为 0 同样是坏的
    expect(mainBox!.height, `${width}px:主区高度为 0`).toBeGreaterThan(80);

    // 恒定尺寸法则:窄屏该"收起",不该让人左右拖
    const overflowX = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflowX, `${width}px:出现了横向滚动`).toBeLessThanOrEqual(1);

    // 甲板的第一条内容必须在视口内(不能被什么东西推到一屏之外)
    const firstCard = page.locator(".oc-queue, .oc-card, .oc-state").first();
    await expect(firstCard).toBeVisible();
    const cardBox = await firstCard.boundingBox();
    expect(cardBox!.y, `${width}px:第一条内容被推到了首屏之外`).toBeLessThan(860);
  });
}

test("左栏在窄屏收成横条,而不是占掉一整屏高", async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 860 });
  await page.goto("/");
  const box = await page.locator(".oc-rail").boundingBox();
  expect(box!.height, "窄屏左栏应当是一条横向导航,不该顶到屏底").toBeLessThan(120);
});

test("宽屏左栏是竖栏并顶到底", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 860 });
  await page.goto("/");
  const box = await page.locator(".oc-rail").boundingBox();
  expect(box!.width, "宽屏左栏应当是 220px 的竖栏").toBeLessThan(280);
  expect(box!.height, "宽屏左栏应当顶到底").toBeGreaterThan(600);
});

test("手机使用四项底栏,历史记录从任务页二级进入", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/");
  const mobile = page.getByRole("navigation", { name: "手机导航" });
  await expect(mobile).toBeVisible();
  await expect(mobile.getByRole("button")).toHaveCount(4);
  await expect(mobile.getByRole("button", { name: "收件箱" })).toHaveAttribute("aria-current", "page");
  const box = await page.locator(".oc-rail").boundingBox();
  expect(box!.y + box!.height).toBeGreaterThanOrEqual(818);

  await mobile.getByRole("button", { name: "任务" }).click();
  await expect(page.getByRole("heading", { name: "任务" })).toBeVisible();
  await page.getByRole("button", { name: "历史记录" }).click();
  await expect(page.getByRole("dialog", { name: "历史记录" })).toBeVisible();
  await expect(mobile.getByRole("button", { name: "任务" })).toHaveAttribute("aria-current", "page");
  // 模态抽屉盖住底栏 —— 关掉才能继续导航。
  await page.getByRole("button", { name: "关闭历史记录" }).click();
  await expect(page.getByRole("dialog", { name: "历史记录" })).toBeHidden();

  await mobile.getByRole("button", { name: "地图" }).click();
  await expect(page).toHaveURL(/v=map/);
  await expect(mobile.getByRole("button", { name: "地图" })).toHaveAttribute("aria-current", "page");
});

/**
 * 手机上的**主动面**不许横向溢出。
 *
 * 原用例断的是「Intent Rail 展开后覆盖完整视口」——那个 rail(`.oc-chat[data-state]`)
 * 随 `c0761b6` 一起没了(它属于已退役的 Panel 助手面;`.oc-chat*` 的样式还留在
 * `index.css` 里,是一批孤儿规则,没有任何组件引用)。
 *
 * 主动面本身没有消失,只是换了承载:现在是「行动」频道里的 `AgentChat`。
 * 原断言想守的东西 —— **窄屏下这一面不能把甲板顶坏** —— 原样保留,只是从
 * 「精确等于视口尺寸」改成更本质的「不横向溢出、留在视口内」:
 * 前者绑死一种布局实现,后者绑的是那个真正会坏的性质(见本文件顶部 P0 那个 979px 的教训)。
 */
test("手机上主动面不横向溢出", async ({ page }) => {
  await page.setViewportSize({ width: 480, height: 820 });
  await page.goto("/?v=act");

  const agent = page.getByRole("region", { name: "后台 agent 对话" });
  await expect(agent).toBeVisible();

  const box = await agent.boundingBox();
  expect(box!.x).toBeGreaterThanOrEqual(0);
  expect(box!.x + box!.width).toBeLessThanOrEqual(480);

  // 整页也不许横向滚动 —— 单看某个元素的盒子会漏掉「另一个元素把 body 撑宽」这种。
  const overflow = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }));
  expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.clientWidth);
});
