/**
 * browser-probe.mjs — 全景层的**浏览器臂**(臂①)。
 *
 * 拓扑是混合式(创始人 2026-08-04 拍板):确定性步骤由本脚本用 Playwright 打真座舱、
 * 吐一份 JSON 给 Zone-0 裁判;「像真人一样探索」那半留给 agent actor,不在这里。
 * 所以本脚本只做**可重放、可断言**的事:登录 → 走到某个面 → 把页面上人真能看见的东西读出来。
 *
 * ## 一条纪律:读页面,不读接口
 *
 * `probe` 出来的每个字段都必须来自**渲染后的 DOM**,不能图省事去 `fetch('/api/cockpit')`。
 * 打接口只能证明「后端返回了什么」,而全景层要证的恰恰是「**人在屏幕上看到了什么**」——
 * 两者之间那一层(裁剪、投影、渲染、身份收窄)正是最容易漂、又最没人守的地方。
 * 唯一的例外是 `principal`:身份不在页面上直接显示,只能问 `/api/me`,这一条显式标注。
 *
 * ## 用法
 *   node browser-probe.mjs --base <url> --user <u> --pass <p> --probe boards
 *   node browser-probe.mjs --base <url> --probe anonymous       # 不登录,验未授权面
 * 输出:单行 JSON 到 stdout(供 bash 侧 `python3 -c` 解析);人读的日志一律走 stderr。
 */
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

// ⚠️ ESM 的裸导入按**本文件所在位置**往上找 node_modules,不看 cwd —— 在 `cockpit/web` 里
//    `cd` 过去再 `node` 这个文件是没用的(第一次跑就撞了这个)。
//    所以显式从 cockpit/web 的 package.json 起解析:全景层复用座舱那份 playwright,
//    不在 e2e/ 下装第二份依赖(装第二份 = 两个版本会各自漂)。
const HERE = path.dirname(fileURLToPath(import.meta.url));
const WEB_PKG = path.resolve(HERE, "../../../cockpit/web/package.json");
const { chromium } = createRequire(WEB_PKG)("playwright");

const args = process.argv.slice(2);
const opt = (name, fallback = "") => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 && args[i + 1] ? args[i + 1] : fallback;
};

const BASE = opt("base", "http://127.0.0.1:5448");
const USER = opt("user");
const PASS = opt("pass");
const PROBE = opt("probe", "boards");
const TIMEOUT = Number(opt("timeout", "30000"));

const log = (...m) => console.error("[browser-probe]", ...m);

async function login(page) {
  await page.goto(BASE, { waitUntil: "domcontentloaded", timeout: TIMEOUT });
  const userField = page.getByLabel("用户名");
  const nav = page.getByRole("navigation", { name: "主导航" });
  // ⚠️ `domcontentloaded` 只等到 HTML,React 还没挂 —— 这时 `count()` 恒为 0,于是
  //    「没有登录框」被误判成「已经登录」,然后干等 nav 直到超时,报的却是"找不到导航"
  //    (离真因最远的那种报错)。所以先等**两者之一**出现,再决定走哪条路。
  // Promise.race + per-branch catch used to turn the first rejected waiter
  // into a false "ready" signal. Under a slow first Vite render that made us
  // skip login and later blame the missing nav. Promise.any means readiness
  // is established only by one locator actually becoming visible.
  const ready = await Promise.any([
    userField.waitFor({ state: "visible", timeout: TIMEOUT }).then(() => "login"),
    nav.waitFor({ state: "visible", timeout: TIMEOUT }).then(() => "nav"),
  ]);
  if (ready === "login") {
    await userField.fill(USER);
    await page.getByLabel("密码").fill(PASS);
    await page.getByRole("button", { name: "进入" }).click();
  }
  // 等一个只有登录后才渲染的东西 —— 点完「进入」只是把请求发出去了。
  // (`partner.spec.ts` 为同一个坑留过注释,`member.spec.ts` 漏了这一步导致整套长期红。)
  await page.getByRole("navigation", { name: "主导航" }).waitFor({ state: "visible", timeout: TIMEOUT });
}

/** 页面上人真能看见的板与卡。**从 DOM 读**,不打接口。 */
async function probeBoards(page) {
  await page.goto(`${BASE}/?v=runs&bv=board`, { waitUntil: "domcontentloaded", timeout: TIMEOUT });
  await page.getByRole("navigation", { name: "主导航" }).waitFor({ state: "visible", timeout: TIMEOUT });
  // 板分组的 aria-label 是 `项目板 <slug>`(见 `WorkItemsDomain::ProjectBoards`)——
  // 它是 UI 侧唯一稳定暴露 board slug 的地方。
  const boards = await page
    .getByRole("region", { name: /^项目板 / })
    .evaluateAll((nodes) =>
      nodes.map((n) => (n.getAttribute("aria-label") || "").replace(/^项目板 /, "").trim()).filter(Boolean),
    );
  // ⚠️ `项目板 <slug>` 只在**回落到项目板**那条路径上才渲染(执行图不可用时);
  //    默认走的是按工作项切板的 `BoardLens`,那里没有 slug 分组 —— 所以 boards 常为空,
  //    不能拿它当主证据。**卡号才是跨面比对的稳定锚**:`BoardCard` 的 meta 里有 `#<id>`。
  const cards = await page
    .locator(".oc-board-card")
    .evaluateAll((nodes) => nodes.map((n) => (n.textContent || "").trim()).filter(Boolean));
  // Card ids are protocol handles, not one storage engine's old `t_<hex>`
  // primary key.  The current authority emits values such as `TASK-2`; keep
  // the same closed character set as the card-detail HTTP boundary and use
  // the rendered `@assignee`/whitespace boundary to avoid swallowing prose.
  const ids = [...new Set(cards
    .map((t) => (t.match(/#([A-Za-z0-9._~-]{1,128})(?=@|\s|$)/) || [])[1])
    .filter(Boolean))];
  return { boards, card_count: cards.length, card_ids: ids, cards: cards.slice(0, 20) };
}

/** 左栏摆出来的频道 —— 身份收窄是否落到了人眼可见的那一层。 */
async function probeNav(page) {
  await page.goto(BASE, { waitUntil: "domcontentloaded", timeout: TIMEOUT });
  const nav = page.getByRole("navigation", { name: "主导航" });
  await nav.waitFor({ state: "visible", timeout: TIMEOUT });
  const items = await nav.getByRole("button").evaluateAll((nodes) =>
    nodes.map((n) => (n.textContent || "").trim()).filter(Boolean),
  );
  return { nav_items: items };
}

/** 快照的来源与新鲜度 —— 用来证「面板连的是真脑,不是 fixture」。 */
async function probeFreshness(page) {
  await page.goto(BASE, { waitUntil: "domcontentloaded", timeout: TIMEOUT });
  await page.getByRole("navigation", { name: "主导航" }).waitFor({ state: "visible", timeout: TIMEOUT });
  // ⚠️ 例外:generator/generated_at 不在页面上直接显示,只能问接口。显式标注为非 DOM 来源。
  const snap = await page.evaluate(async () => {
    const r = await fetch("/api/cockpit", { credentials: "same-origin" });
    if (!r.ok) return { http: r.status };
    const j = await r.json();
    return { http: 200, generator: j.generator, generated_at: j.generated_at, sources: Object.keys(j.sources || {}) };
  });
  return { snapshot_meta: snap, _source: "api (页面不显示 generator,唯一例外)" };
}

/** 不登录时公网面给什么 —— 「认不出身份 = 匿名,不是创始人」的浏览器侧证据。 */
async function probeAnonymous(page) {
  const res = await page.goto(BASE, { waitUntil: "domcontentloaded", timeout: TIMEOUT });
  // 同 login():等 React 挂上再判断,否则「登录框还没渲染」会被读成「没有登录框」。
  await Promise.any([
    page.getByRole("button", { name: "进入" }).waitFor({ state: "visible", timeout: TIMEOUT }),
    page.getByRole("navigation", { name: "主导航" }).waitFor({ state: "visible", timeout: TIMEOUT }),
  ]);
  const me = await page.evaluate(async () => {
    const r = await fetch("/api/me", { credentials: "same-origin" });
    return r.ok ? r.json() : { http: r.status };
  });
  const loginVisible = (await page.getByRole("button", { name: "进入" }).count()) > 0;
  const navVisible = (await page.getByRole("navigation", { name: "主导航" }).count()) > 0;
  return { http: res?.status() ?? null, me, login_form_visible: loginVisible, nav_visible: navVisible };
}

/**
 * 屏幕上的消息里**点名了哪些卡**(P3 挑选被比较主题用)。
 *
 * ⚠️ 必须从**屏幕**取,不能从大脑快照取:`messages` 是 **panel 侧合成的**
 * (大脑快照里压根没有这个键,它只有 `decision_queue` / `health` / `focus`)。
 * 去大脑那儿找会永远找不到,然后把"没有共同主题"误报成"系统没消息"
 * —— 2026-08-05 第一版正是这么错的。
 */
async function probeMessageCards(page) {
  await page.goto(`${BASE}/`, { waitUntil: "domcontentloaded", timeout: TIMEOUT });
  await page.getByRole("navigation", { name: "主导航" }).waitFor({ state: "visible", timeout: TIMEOUT });
  const ids = await page.locator("article.oc-card").evaluateAll((nodes) => {
    const out = [];
    for (const n of nodes) {
      // Exact WorkItem boards contain `/`, and Card ids are opaque handles.
      // Greedy board matching intentionally leaves the final path segment as
      // the card id (`kanban://<board>/<card>`).
      const m = (n.textContent || "").match(
        /kanban:\/\/([A-Za-z0-9._~/-]{1,255})\/([A-Za-z0-9._~-]{1,128})/,
      );
      if (m) out.push({ board: m[1], card: m[2] });
    }
    return out;
  });
  return { count: ids.length, cards: ids.slice(0, 10) };
}

/**
 * **关于某一张卡**,人在屏幕上看到的那一段(P3 的人侧素材)。
 *
 * ⚠️ 取的是**那一条消息**,不是整个首屏。P3 比的是"同一张卡的两种分辨率",
 * 拿整屏去比 `work_context` 等于拿"今天所有要你决的事"比"这张卡的细节" ——
 * 那是两个问题,判出来的"不一致"没有信息量(2026-08-05 第一版正是这么错的)。
 */
async function probeCard(page) {
  const card = opt("card");
  if (!card) throw new Error("--card <task_id> required for probe=card");
  await page.goto(`${BASE}/`, { waitUntil: "domcontentloaded", timeout: TIMEOUT });
  await page.getByRole("navigation", { name: "主导航" }).waitFor({ state: "visible", timeout: TIMEOUT });
  // 一条消息 = 一个 `<article class="oc-card">`(见 `MessageCard.tsx`)。
  const entries = await page.locator("article.oc-card").evaluateAll(
    (nodes, id) => nodes.map((n) => (n.textContent || "").trim()).filter((t) => t.includes(id)),
    card,
  );
  return { card, found: entries.length, text: entries.join("\n\n---\n\n").slice(0, 4000) };
}

/**
 * 「接入」页的实际展示内容(M0 用:让 actor **读页面照做**,而不是脚本里硬编码装机命令)。
 *
 * ⚠️ `OnboardingDomain.tsx` 自己的注释写着「这一页是静态文案，不是从大脑投影来的真相——
 * 它会和 one-creator 的 docs/、Distribution release 漂移」。这正是 M0 要抓的东西:
 * 把**这一刻页面上真实显示的文字**取出来,而不是从源码 `onboarding.ts` 里读 ——
 * 后者验证的是"文案写对了没",前者验证的是"人真的能照它走通"，两者不是一回事。
 */
async function probeOnboarding(page) {
  await page.goto(`${BASE}/?v=onboarding`, { waitUntil: "domcontentloaded", timeout: TIMEOUT });
  await page.getByRole("navigation", { name: "主导航" }).waitFor({ state: "visible", timeout: TIMEOUT });
  const steps = await page.locator("article").evaluateAll((nodes) =>
    nodes.map((n) => {
      const h2 = n.querySelector("h2");
      const pres = Array.from(n.querySelectorAll("pre")).map((p) => (p.textContent || "").trim());
      const text = (n.textContent || "").trim();
      return { title: h2 ? h2.textContent?.trim() : null, code_blocks: pres, text: text.slice(0, 1500) };
    }).filter((s) => s.title),
  );
  return { steps, step_count: steps.length };
}

/**
 * 「我的手」面板:签发一把新机器的准入 token(M0 用)。
 *
 * ⚠️ 这一步是**机械的**(填一个名字、点一个按钮),不是「像真人一样探索」——
 * `browser-probe.mjs` 文件头的纪律允许脚本做确定性步骤,只有需要判断的那半留给 actor。
 * 价值不在"谁点的按钮",在于**拿到的是这一刻页面真实渲染出的、带一次性明文 token 的
 * 装机命令**,而不是脚本里手编一条格式类似的假命令。
 */
async function probeIssueHand(page) {
  const label = opt("hand-label", `e2e-m0-${Date.now()}`);
  const engine = opt("hand-engine", "cc");
  await page.goto(`${BASE}/?v=onboarding`, { waitUntil: "domcontentloaded", timeout: TIMEOUT });
  await page.getByRole("navigation", { name: "主导航" }).waitFor({ state: "visible", timeout: TIMEOUT });
  await page.getByPlaceholder("mac-air").fill(label);
  await page.locator("select").filter({ hasText: "Claude Code" }).selectOption(engine);
  await page.getByRole("button", { name: "添加一台机器" }).click();
  const alert = page.getByRole("alert").filter({ hasText: "粘贴执行" });
  await alert.waitFor({ state: "visible", timeout: TIMEOUT });
  const command = (await alert.locator("code").textContent())?.trim() || "";
  return { label, engine, command, minted: Boolean(command) };
}

const PROBES = {
  boards: probeBoards,
  nav: probeNav,
  freshness: probeFreshness,
  anonymous: probeAnonymous,
  card: probeCard,
  "message-cards": probeMessageCards,
  onboarding: probeOnboarding,
  "issue-hand": probeIssueHand,
};

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await context.newPage();
let out;
try {
  if (PROBE !== "anonymous") await login(page);
  const fn = PROBES[PROBE];
  if (!fn) throw new Error(`unknown probe: ${PROBE}`);
  out = { ok: true, probe: PROBE, ...(await fn(page)) };
} catch (e) {
  log("failed:", e?.message ?? e);
  out = { ok: false, probe: PROBE, error: String(e?.message ?? e) };
} finally {
  await browser.close();
}
console.log(JSON.stringify(out));
process.exit(out.ok ? 0 : 1);
