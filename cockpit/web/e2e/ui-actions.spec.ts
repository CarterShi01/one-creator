import { expect, test, type Page } from "@playwright/test";

/**
 * UI Action 契约与故事 —— **驱动入口自 ADR 0088 起换成 ⌘P 命令面板**。
 *
 * ## 为什么整份重写
 *
 * 这些故事原本经「展开 OC 助手」发问,由 panel 侧的 Function Calling 循环提出
 * `UiActionCall` 提案,再自动执行。`c0761b6`(2026-08-03「退役 Panel 本地 Function
 * Calling,净删 3920 行,座舱侧零 LLM 代码」)把那个面和 `/api/bot/runs` 一起删了,
 * 于是**每一条故事都卡在第一行的 `getByRole("button", {name:/展开 OC 助手/})` 上**,
 * 而这个 spec 在 `cockpit-validate` 的 CI 步骤里 —— 也就是说这道闸自那天起长期红。
 *
 * 被删的是**入口**,不是**能力**:`actions/registry.ts::executeUiAction` 一行没动,
 * 三类动作(`ui.navigate` / `ui.select-object` / `ui.apply-filter`)与页面筛选闭集
 * `contract/page-filters.ts` 都还是活契约。ADR 0088 之后它**唯一的调用方**是
 * `Shell.tsx` 传给 `CommandPalette` 的那一个 —— 所以等价入口就是 ⌘P,
 * 而且比原来更好:**零模型、确定性、不计配额**,故事因此不再需要 mock 一个 LLM 回合。
 *
 * ## 一条也没少
 *
 * `palette.ts::buildDestinations()` 同时吐出频道(`ui.navigate`)、快照里每个对象
 * (`ui.select-object`)和每条枚举型筛选(`ui.navigate` + `ui.apply-filter` 二连),
 * 所以原来三组故事全部有等价目的地。两处诚实的差异,不藏:
 *
 *   · 原 `map` 那条改成 `act` —— `map` 不是频道目的地(它是资源树的落点,由对象选中带过去),
 *     而 `act` 是;拿一个够不到的 case 换一个够得到的,不虚报覆盖。
 *   · 原「preview 授权档仍须人点」负例**退役**,理由见文末那段注释。
 */

/**
 * 打开 ⌘P,输入 label,点中第一个匹配的**目的地**。
 *
 * ⚠️ 必须排掉「记一条到大脑(项目记忆 / 团队)」那颗动作按钮:它排在目的地列表**之前**,
 * 而它的文案里同时含「项目」和「团队」—— 不排掉的话,`项目` / `团队` 两个频道会点到它身上。
 * 目的地之间不必担心:`matchDestinations` 按 rank 排序(频道 < 对象 < 筛选),`.first()` 稳定。
 */
const COMPOSE_BUTTON = "记一条到大脑";

async function openPalette(page: Page) {
  // ① 先等应用真的挂上 —— ⌘P 的监听器装在 `Shell` 的 useEffect 里,页面还没 hydrate 时
  //    按键是空放,而空放之后 `toBeVisible()` 只会干等到超时。
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
  const palette = page.getByRole("dialog", { name: "命令面板" });
  // ② 按键本身要可重试:`fullyParallel` 下多个 chromium 抢焦点,第一次 press 可能落空。
  //    重试比调大超时诚实 —— 丢的是按键,不是渲染慢。
  await expect(async () => {
    await page.keyboard.press("ControlOrMeta+p");
    await expect(palette).toBeVisible({ timeout: 1500 });
  }).toPass({ timeout: 15_000 });
  return palette;
}

async function jumpTo(page: Page, label: string): Promise<void> {
  const palette = await openPalette(page);
  await palette.getByLabel("导航或问系统").fill(label);
  await palette
    .getByRole("button")
    .filter({ hasText: label })
    .filter({ hasNotText: COMPOSE_BUTTON })
    .first()
    .click();
  await expect(palette).toBeHidden();
}

/**
 * `home` 是默认频道,地址栏**不带** `v=` 参数 —— 断言时要按这个分叉,
 * 否则 home 上的每一条都会因为找不到 `v=home` 而假红。
 */
function viewUrlPattern(view: string): RegExp {
  return view === "home" ? /^[^?]*\/(\?|$)/ : new RegExp(`v=${view}`);
}

const navigationCases = [
  { view: "home", label: "收件箱", start: "/?v=projects" },
  { view: "act", label: "行动", start: "/" },
  { view: "runs", label: "任务", start: "/" },
  { view: "cron", label: "定时", start: "/" },
  { view: "goals", label: "目标", start: "/" },
  { view: "projects", label: "项目", start: "/" },
  { view: "team", label: "团队", start: "/" },
  { view: "infra", label: "基础设施", start: "/" },
  { view: "onboarding", label: "接入", start: "/" },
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
    // 目的地标签由 `palette.ts::filterDestinations()` 拼成 `${view} · ${key}=${value}`。
    await jumpTo(page, `${item.view} · ${item.key}=${item.value}`);
    // 二连的两步都要落地:先到那一页(`ui.navigate`),再落筛选(`ui.apply-filter`)。
    // 只断筛选参数会漏掉「第一步没跳成、第二步却报成功」这种序列断裂。
    await expect(page).toHaveURL(viewUrlPattern(item.view));
    await expect(page).toHaveURL(new RegExp(`${item.key}=${item.value}`));
  });
}

/**
 * ★ 闭集不许漏 —— 页面筛选的**每一个** view 都必须在 ⌘P 里摆得出来。
 *
 * 这条替掉原来那个「preview 授权档仍须人点」的负例。**授权档随助手面一起没了**:
 * `preview` 的语义是「模型补了未明确的副作用,冻结这个精确调用交人确认」,
 * 而零模型的座舱里没有「模型补的副作用」这回事 —— 保留它就是在测一个不存在的东西
 * (和 `/api/bot/runs` 同理)。
 *
 * 换上来的这条守的是同一类风险的**现存形态**:`PAGE_FILTERS` 是 `contract/` 里的
 * 单一真相源,而 `filterDestinations()` 是它在人这一侧的出口。有人给闭集加了一个 view
 * 却没让它出现在目的地索引里,不会有任何东西报错 —— 那个 view 就此对人不可达。
 */
test("页面筛选闭集在 ⌘P 里全部可达", async ({ page }) => {
  await page.goto("/");
  const palette = await openPalette(page);

  for (const view of new Set(filterCases.map((c) => c.view))) {
    await palette.getByLabel("导航或问系统").fill(`${view} · `);
    await expect(
      palette.getByRole("button").filter({ hasText: `${view} · ` }).first(),
      `筛选 view "${view}" 在 ⌘P 目的地索引里不可达`,
    ).toBeVisible();
  }
});
