import { expect, test } from "@playwright/test";

/**
 * Breakpoint smoke coverage, pinning down a severe layout bug so it never
 * recurs.
 *
 * What the bug looked like: at a viewport just under the layout breakpoint,
 * the grid declared only one explicit row, so the main area fell into an
 * implicit second row and the first row collapsed to zero height. The left
 * rail's sticky positioning and min-height were not reset at that width,
 * because the media query resetting them was declared before it in the
 * stylesheet and lost at equal specificity. So the left rail escaped that
 * zero-height row and floated as an opaque full-viewport panel, covering
 * the entire message deck edge to edge — a person saw a completely blank
 * screen.
 *
 * So the assertion here is not "does the screenshot look right," it is
 * "these two boxes must never overlap" — that is the actual bug. Screenshot
 * comparison lives in a separate visual spec; this file owns structure,
 * that one owns appearance.
 */

/** Covers one width on each side of the breakpoint, plus several
 real-world window widths. */
const WIDTHS = [
  1512, // external large monitor
  1280, // a common laptop width
  1100,
  1024, // iPad landscape
  981, // just above the breakpoint
  980, // exactly at the breakpoint
  979, // just below the breakpoint — where everything started breaking
  916, // the exact width the bug was first observed at
  768,
  480, // phone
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

    // the two boxes' rectangles must never intersect (1px of subpixel
    // tolerance allowed)
    const overlaps =
      railBox!.x < mainBox!.x + mainBox!.width - 1 &&
      railBox!.x + railBox!.width - 1 > mainBox!.x &&
      railBox!.y < mainBox!.y + mainBox!.height - 1 &&
      railBox!.y + railBox!.height - 1 > mainBox!.y;
    expect(overlaps, `${width}px:左栏盖住了主区(P0-1 回归)`).toBe(false);

    // the main area must genuinely have content on screen — not
    // overlapping but collapsed to zero height is equally broken
    expect(mainBox!.height, `${width}px:主区高度为 0`).toBeGreaterThan(80);

    // the fixed-size rule: a narrow screen should collapse content, never
    // force horizontal scrolling
    const overflowX = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflowX, `${width}px:出现了横向滚动`).toBeLessThanOrEqual(1);

    // the deck's first item must be within the viewport, not pushed off
    // screen by something else
    const firstCard = page.locator(".oc-queue, .oc-card, .oc-state").first();
    await expect(firstCard).toBeVisible();
    const cardBox = await firstCard.boundingBox();
    expect(cardBox!.y, `${width}px:第一条内容被推到了首屏之外`).toBeLessThan(860);
  });
}

test("左栏在窄屏收成横条,而不是占掉一整屏高", async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 860 });
  await page.goto("/");
  const rail = page.locator(".oc-rail");
  await expect(rail).toBeVisible();
  const box = await rail.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.height, "窄屏左栏应当是一条横向导航,不该顶到屏底").toBeLessThan(120);
});

test("宽屏左栏是竖栏并顶到底", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 860 });
  await page.goto("/");
  const rail = page.locator(".oc-rail");
  await expect(rail).toBeVisible();
  const box = await rail.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.width, "宽屏左栏应当是 220px 的竖栏").toBeLessThan(280);
  expect(box!.height, "宽屏左栏应当顶到底").toBeGreaterThan(600);
});

test("手机使用四个主入口加更多菜单,历史记录从工作页二级进入", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/");
  const mobile = page.getByRole("navigation", { name: "手机导航" });
  await expect(mobile).toBeVisible();
  await expect(mobile.getByRole("button")).toHaveCount(5);
  await expect(mobile.getByRole("button", { name: "今日" })).toHaveAttribute("aria-current", "page");
  const rail = page.locator(".oc-rail");
  await expect(rail).toBeVisible();
  const box = await rail.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.y + box!.height).toBeGreaterThanOrEqual(818);

  await mobile.getByRole("button", { name: "工作", exact: true }).click();
  await expect(page.getByRole("heading", { name: "工作" })).toBeVisible();
  await page.getByRole("button", { name: "历史记录" }).click();
  await expect(page.getByRole("dialog", { name: "历史记录" })).toBeVisible();
  await expect(mobile.getByRole("button", { name: "工作", exact: true })).toHaveAttribute("aria-current", "page");
  // a modal drawer covers the bottom bar — it must be closed before
  // navigation can continue
  await page.getByRole("button", { name: "关闭历史记录" }).click();
  await expect(page.getByRole("dialog", { name: "历史记录" })).toBeHidden();

  await mobile.getByRole("button", { name: "工作台" }).click();
  await expect(page).toHaveURL(/v=runtime/);
  await expect(mobile.getByRole("button", { name: "工作台" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByTitle("Omnigent 工作台")).toHaveAttribute(
    "src", "https://runtime.example.test/",
  );

  await mobile.getByRole("button", { name: "更多" }).click();
  const moreMenu = page.getByRole("menu", { name: "更多页面" });
  await expect(moreMenu).toBeVisible();
  await expect(moreMenu.getByRole("menuitem")).toHaveCount(5);
  await expect(moreMenu.getByRole("menuitem").first()).toBeFocused();
  await moreMenu.getByRole("menuitem", { name: "空间" }).click();
  await expect(page).toHaveURL(/v=map/);

  await mobile.getByRole("button", { name: "更多" }).click();
  await expect(moreMenu).toBeVisible();
  await moreMenu.getByRole("menuitem", { name: "系统与设置" }).click();
  await expect(page).toHaveURL(/v=onboarding/);
  await expect(page.getByRole("heading", { level: 1, name: "系统与设置" })).toBeVisible();
  await expect(mobile.getByRole("button", { name: "更多" })).toHaveAttribute("aria-current", "page");
});

/**
 * The active conversation surface must not overflow horizontally on a phone.
 *
 * The original case asserted that an intent rail expanded to cover the
 * full viewport — that rail was removed along with the retired panel
 * assistant surface (its styles are still present as orphaned rules with
 * no component referencing them).
 *
 * The active surface itself did not disappear, only its carrier changed —
 * it is now the chat component in the action channel. What the original
 * assertion actually guarded — this surface must not break the deck on a
 * narrow screen — is preserved unchanged, just restated from "exactly
 * equals the viewport size" to the more essential "does not overflow
 * horizontally, stays within the viewport": the former locks in one layout
 * implementation, the latter locks in the property that actually breaks
 * (see this file's opening lesson about the breakpoint bug).
 */
test("手机上主动面不横向溢出", async ({ page }) => {
  await page.setViewportSize({ width: 480, height: 820 });
  await page.goto("/?v=act");

  const agent = page.getByRole("region", { name: "后台 agent 对话" });
  await expect(agent).toBeVisible();

  const box = await agent.boundingBox();
  expect(box!.x).toBeGreaterThanOrEqual(0);
  expect(box!.x + box!.width).toBeLessThanOrEqual(480);

  // the whole page must not scroll horizontally either — checking only one
  // element's box would miss a different element widening the body
  const overflow = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }));
  expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.clientWidth);
});
