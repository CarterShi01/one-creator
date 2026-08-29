import { expect, test, type Page } from "@playwright/test";

/**
 * The UI-action contract and its test stories — the driving entry point is
 * now the command palette.
 *
 * Why this file was rewritten entirely: these stories used to ask a
 * question through an assistant panel, which drove a function-calling loop
 * on the panel side that proposed a UI action and executed it
 * automatically. That whole panel and its supporting endpoint were removed,
 * so every story got stuck on its very first line waiting for a button that
 * no longer existed — and this spec runs in the validation CI step, meaning
 * that gate had been red for a long stretch.
 *
 * What was removed was the entry point, not the capability: the action
 * executor was untouched, and the three action kinds (navigate,
 * select-object, apply-filter) plus the page-filter closed set are all
 * still live contracts. Its sole remaining caller is the command palette
 * wired up in the shell — so the equivalent entry point is the command
 * palette, and it is actually better: zero-model, deterministic, no quota
 * spent, so these stories no longer need to mock an LLM turn.
 *
 * Nothing lost coverage: the palette's destination builder emits channels,
 * every object in the snapshot, and every enumerable filter as a
 * navigate-plus-apply-filter pair, so all three original story groups have
 * an equivalent destination. Two honest differences, not hidden: one
 * destination that named an unreachable case was swapped for one that
 * actually exists, an object-selection landing point rather than a channel
 * destination, trading an unreachable case for a reachable one rather than
 * overstating coverage; and a negative-case story about a manually-approved
 * preview tier was retired, explained at the end of this file.
 */

/**
 * Opens the command palette, types a label, clicks the first matching
 * destination.
 *
 * Must exclude the "note to brain" action button: it ranks above the
 * destination list and its label happens to contain both "project" and
 * "team," so without excluding it, those two channel searches would click
 * it by mistake. No such risk among destinations themselves — matching
 * ranks channels before objects before filters, so taking the first match
 * is stable.
 */
const COMPOSE_BUTTON = "记一条到大脑";

async function openPalette(page: Page) {
  // wait for the app to actually mount first — the palette's key listener
  // is attached in an effect, and pressing before hydration is a no-op that
  // would only time out waiting for visibility
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
  const palette = page.getByRole("dialog", { name: "命令面板" });
  // the keypress itself must be retryable: under parallel test execution,
  // multiple browser instances compete for focus and the first press can
  // miss. Retrying is more honest than raising the timeout — what's lost is
  // the keypress, not slow rendering
  await expect(async () => {
    await page.keyboard.press("ControlOrMeta+p");
    await expect(palette).toBeVisible({ timeout: 1500 });
  }).toPass({ timeout: 15_000 });
  return palette;
}

async function jumpTo(page: Page, label: string): Promise<void> {
  const palette = await openPalette(page);
  await palette.getByLabel("搜索对象或跳转页面").fill(label);
  await palette
    .getByRole("button")
    .filter({ hasText: label })
    .filter({ hasNotText: COMPOSE_BUTTON })
    .first()
    .click();
  await expect(palette).toBeHidden();
}

/**
 * `home` is the default channel and carries no view param in the address
 * bar — assertions must branch on this, or every home-channel case would
 * falsely fail looking for a param that is never there.
 */
function viewUrlPattern(view: string): RegExp {
  return view === "home" ? /^[^?]*\/(\?|$)/ : new RegExp(`v=${view}`);
}

const navigationCases = [
  { view: "home", label: "今日", start: "/?v=projects" },
  { view: "act", label: "发起", start: "/" },
  { view: "runs", label: "工作", start: "/" },
  { view: "runtime", label: "工作台", start: "/" },
  { view: "cron", label: "自动化", start: "/" },
  { view: "goals", label: "目标", start: "/" },
  { view: "projects", label: "项目", start: "/" },
  { view: "team", label: "团队", start: "/" },
  { view: "infra", label: "基础设施", start: "/" },
  { view: "onboarding", label: "系统与设置", start: "/" },
] as const;

for (const item of navigationCases) {
  test(`UI Action 导航并验证 ${item.view}`, async ({ page }) => {
    await page.goto(item.start);
    await jumpTo(page, item.label);
    await expect(page).toHaveURL(viewUrlPattern(item.view));
  });
}

const objectCases = [
  { ref: "area:venture", label: "创业变现", heading: "创业变现" },
  { ref: "goal:first-3-users", label: "拿到 3 个外部真实用户", heading: "拿到 3 个外部真实用户" },
  { ref: "project:one-creator", label: "One-Creator", heading: "One-Creator" },
  { ref: "role:cto", label: "cto", heading: "cto" },
  { ref: "team-resource:github", label: "github", heading: "github" },
  { ref: "infra:core-host", label: "Core Ubuntu Host", heading: "Core Ubuntu Host" },
] as const;

for (const item of objectCases) {
  test(`UI Action 打开并验证对象 ${item.ref}`, async ({ page }) => {
    await page.goto("/");
    await jumpTo(page, item.label);
    await expect(page).toHaveURL(new RegExp(`obj=${encodeURIComponent(item.ref)}`));
    await expect(page.getByRole("heading", { name: item.heading, exact: true })).toBeVisible();
  });
}

const filterCases = [
  { view: "home", key: "act", value: "know" },
  { view: "home", key: "f", value: "infra" },
  { view: "runs", key: "st", value: "blocked" },
  { view: "runs", key: "hold", value: "system" },
  { view: "projects", key: "dim", value: "area" },
  { view: "team", key: "lens", value: "health" },
  { view: "infra", key: "axis", value: "gap" },
] as const;

for (const item of filterCases) {
  test(`UI Action 应用并验证筛选 ${item.view}.${item.key}=${item.value}`, async ({ page }) => {
    await page.goto("/");
    // the destination label is assembled as "view · key=value"
    await jumpTo(page, `${item.view} · ${item.key}=${item.value}`);
    // both steps of the pair must land: navigate to the page, then apply
    // the filter. Asserting only the filter param would miss a broken
    // sequence where the first step silently failed to navigate but the
    // second still reported success
    await expect(page).toHaveURL(viewUrlPattern(item.view));
    await expect(page).toHaveURL(new RegExp(`${item.key}=${item.value}`));
  });
}

/**
 * The closed set must not have a gap — every page-filter view must be
 * reachable from the command palette.
 *
 * This replaces the earlier negative-case story about a manually-approved
 * preview tier. That tier disappeared along with the assistant panel: it
 * meant "a model filled in an unstated side effect, so freeze this exact
 * call for a person to confirm" — and a zero-model cockpit has no such
 * thing as a model-filled side effect, so keeping that test would mean
 * testing something that no longer exists.
 *
 * What replaced it guards the current shape of the same risk class: the
 * page-filter contract is the single source of truth, and the destination
 * builder is its human-facing exit. If someone adds a view to the closed
 * set without also surfacing it in the destination index, nothing would
 * error — that view would simply become unreachable to a person.
 */
test("页面筛选闭集在 ⌘P 里全部可达", async ({ page }) => {
  await page.goto("/");
  const palette = await openPalette(page);

  for (const view of new Set(filterCases.map((c) => c.view))) {
    await palette.getByLabel("搜索对象或跳转页面").fill(`${view} · `);
    await expect(
      palette.getByRole("button").filter({ hasText: `${view} · ` }).first(),
      `筛选 view "${view}" 在 ⌘P 目的地索引里不可达`,
    ).toBeVisible();
  }
});
