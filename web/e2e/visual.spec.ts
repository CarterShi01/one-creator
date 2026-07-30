import { expect, test, type Page } from "@playwright/test";

/**
 * 视觉回归 —— 管"观感",结构由 breakpoints.spec.ts 管。
 *
 * ## 为什么必须 mask
 * 页面上有一批**随时间漂**的东西:状态芯片里的"19 小时前"、趋势线(依赖本机观测历史)。
 * 不 mask 就会每天红一次,而**每天都红的门禁等于没有门禁** —— 人会开始习惯性忽略它,
 * 于是真正的回归也一起被忽略掉。这是回归测试最常见的死法。
 *
 * ## 首次运行
 * `npx playwright test --update-snapshots` 生成基线,基线要进 git。
 * 换机器/换 Edge 大版本后基线会漂,那时**先人眼看一遍 diff 再更新**,别无脑 -u。
 */

/** 随时间漂的区域,截图时盖掉。 */
function volatile(page: Page) {
  return [page.locator(".oc-status-chip"), page.locator(".oc-spark")];
}

async function settle(page: Page) {
  // 等字体上屏,否则第一帧是回退字体,截出来的宽度全不对
  await page.evaluate(() => document.fonts.ready);
  // 关掉动画,免得截到过渡中间态
  await page.addStyleTag({
    content: `*, *::before, *::after { animation: none !important; transition: none !important; }`,
  });
}

const VIEWS = [
  { name: "deck-queue", url: "/?mode=queue", label: "消息甲板(队列)" },
  { name: "deck-list", url: "/", label: "消息甲板(列表)" },
  { name: "deck-decide", url: "/?mode=list&act=decide", label: "消息甲板(只看等我拍板)" },
  { name: "runs", url: "/?v=runs", label: "运行(只读投影)" },
  { name: "task-detail", url: "/?v=task&task=task_fixture_direct_01", label: "工作项详情(opaque 深链)" },
  { name: "run-detail", url: "/?v=run&run=one-creator%3A312", label: "旧 Run 深链→工作项详情" },
  { name: "records", url: "/?v=records", label: "记录(权威索引)" },
  { name: "goals", url: "/?v=map&kind=goals", label: "目标域(领域折叠)" },
  { name: "goals-open", url: "/?v=map&kind=goals&area=venture", label: "目标域(领域展开)" },
  { name: "projects", url: "/?v=map&kind=projects", label: "项目域" },
  { name: "team-roster", url: "/?v=map&kind=team", label: "团队花名册" },
  { name: "team-catalog", url: "/?v=map&kind=team&lens=catalog", label: "资源目录" },
  { name: "infra", url: "/?v=map&kind=infra", label: "基建域" },
  { name: "infra-gap", url: "/?v=map&kind=infra&axis=gap", label: "基建域(哪张牌不在手)" },
  { name: "object-area", url: "/?v=map&kind=goals&obj=area%3Aventure", label: "领域对象页" },
  { name: "object-goal", url: "/?v=map&kind=goals&obj=goal%3Afirst-3-users", label: "目标对象页" },
  { name: "object-project", url: "/?v=map&kind=projects&obj=project%3Aone-creator", label: "项目对象页" },
  { name: "object-role", url: "/?v=map&kind=team&obj=role%3Ateam-consult", label: "角色对象页" },
  { name: "object-infra", url: "/?v=map&kind=infra&obj=infra%3Al3-host", label: "基建原子对象页" },
] as const;

for (const view of VIEWS) {
  for (const theme of ["dark", "light"] as const) {
    test(`${view.label} · ${theme}`, async ({ page }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      // 主题从 localStorage 读(见 theme.ts / index.html 的防闪脚本)
      await page.addInitScript((t) => {
        localStorage.setItem("oc-cockpit:theme:v1", t as string);
      }, theme);
      await page.goto(view.url);
      await settle(page);
      await expect(page).toHaveScreenshot(`${view.name}-${theme}.png`, {
        fullPage: false,
        mask: volatile(page),
        maskColor: "#808080",
      });
    });
  }
}

test("窄屏首屏(916px)—— P0-1 那个宽度的观感基线", async ({ page }) => {
  await page.setViewportSize({ width: 916, height: 820 });
  await page.goto("/");
  await settle(page);
  await expect(page).toHaveScreenshot("narrow-916.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("手机收件箱底栏", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/");
  await settle(page);
  await expect(page).toHaveScreenshot("mobile-inbox-390.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("手机运行与记录入口", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/?v=runs");
  await settle(page);
  await expect(page).toHaveScreenshot("mobile-runs-390.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("手机项目对象页", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/?v=map&kind=projects&obj=project%3Aone-creator");
  await settle(page);
  await expect(page).toHaveScreenshot("mobile-object-project-390.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("紧凑密度下的表格", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => localStorage.setItem("oc-cockpit:density:v1", "compact"));
  await page.goto("/?v=infra");
  await settle(page);
  await expect(page).toHaveScreenshot("infra-compact.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("意图栏展开与修改模式", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem("oc-cockpit:theme:v1", "light");
    localStorage.setItem("oc-cockpit:chat-open:v1", "1");
  });
  await page.goto("/?v=goals");
  await page.getByRole("radio", { name: "修改系统" }).click();
  await settle(page);
  await expect(page).toHaveScreenshot("intent-rail-change-light.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("意图栏派任务模式", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem("oc-cockpit:theme:v1", "light");
    localStorage.setItem("oc-cockpit:chat-open:v1", "1");
  });
  await page.goto("/?v=map&kind=projects");
  await page.getByRole("radio", { name: "派执行卡" }).click();
  await settle(page);
  await expect(page).toHaveScreenshot("intent-rail-delegate-light.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("意图栏直接管理基建模式", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem("oc-cockpit:theme:v1", "light");
    localStorage.setItem("oc-cockpit:chat-open:v1", "1");
  });
  await page.goto("/?v=map&kind=infra&obj=infra%3Acore-host");
  await page.getByRole("radio", { name: "管理基建" }).click();
  await settle(page);
  await expect(page).toHaveScreenshot("intent-rail-infra-manage-light.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("桌面新建工作项表单", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => localStorage.setItem("oc-cockpit:theme:v1", "light"));
  await page.goto("/?v=runs");
  await page.getByRole("button", { name: "新建工作项" }).click();
  await settle(page);
  await expect(page).toHaveScreenshot("create-work-item-desktop-light.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("手机 AI 引导创建", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/?v=runs");
  await page.getByRole("button", { name: "新建工作项" }).click();
  await page.getByRole("radio", { name: "AI 引导" }).click();
  await settle(page);
  await expect(page).toHaveScreenshot("create-guided-mobile.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("完成 Task 的项目记忆候选", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => localStorage.setItem("oc-cockpit:theme:v1", "light"));
  await page.goto("/?v=records");
  await page.getByRole("button", { name: "沉淀为项目记忆" }).first().click();
  await settle(page);
  await expect(page).toHaveScreenshot("task-memory-candidate-light.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("窄屏意图栏是覆盖层,不把主区压成窄条", async ({ page }) => {
  await page.setViewportSize({ width: 480, height: 820 });
  await page.addInitScript(() => localStorage.setItem("oc-cockpit:chat-open:v1", "1"));
  await page.goto("/");
  await settle(page);
  await expect(page).toHaveScreenshot("intent-rail-narrow.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});
