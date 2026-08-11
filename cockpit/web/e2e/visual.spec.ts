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
  { name: "workitem-detail", url: "/?v=workitem&workitem=wi_fixture_projection", label: "工作项详情(opaque 深链)" },
  { name: "run-detail", url: "/?v=run&run=one-creator%2Fwi_fixture_projection-cockpit%3A312", label: "Card Run 详情" },
  { name: "cron", url: "/?v=cron", label: "定时(排期与产能)" },
  { name: "records", url: "/?v=runs&hist=1", label: "历史记录(运行页二级抽屉)" },
  { name: "goals", url: "/?v=map&kind=goals", label: "目标域(领域折叠)" },
  { name: "goals-open", url: "/?v=map&kind=goals&area=venture", label: "目标域(领域展开)" },
  { name: "projects", url: "/?v=map&kind=projects", label: "项目域" },
  { name: "team-roster", url: "/?v=map&kind=team", label: "团队花名册" },
  { name: "team-catalog", url: "/?v=map&kind=team&lens=catalog", label: "资源目录" },
  { name: "infra", url: "/?v=map&kind=infra", label: "基建域" },
  { name: "infra-gap", url: "/?v=map&kind=infra&axis=gap", label: "基建域(哪张牌不在手)" },
  { name: "infra-backing", url: "/?v=map&kind=infra&axis=backing", label: "基建域(能用什么)" },
  { name: "object-area", url: "/?v=map&kind=goals&obj=area%3Aventure", label: "领域对象页" },
  { name: "object-goal", url: "/?v=map&kind=goals&obj=goal%3Afirst-3-users", label: "目标对象页" },
  { name: "object-project", url: "/?v=map&kind=projects&obj=project%3Aone-creator", label: "项目对象页" },
  { name: "object-role", url: "/?v=map&kind=team&obj=role%3Ateam-consult", label: "角色对象页" },
  { name: "object-infra", url: "/?v=map&kind=infra&obj=infra%3Abridge-socat-browser", label: "基建原子对象页" },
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

test("基建异常展开显示波及能力", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => localStorage.setItem("oc-cockpit:theme:v1", "light"));
  await page.goto("/?v=map&kind=infra");
  await page.getByRole("button", { name: /需要你处理/ }).click();
  await expect(page.getByText("失能 1", { exact: true })).toBeVisible();
  await settle(page);
  await expect(page).toHaveScreenshot("infra-alerts-open-light.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("行动面直接问后台", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem("oc-cockpit:theme:v1", "light");
  });
  await page.goto("/?v=act");
  await expect(page.getByRole("region", { name: "后台 agent 对话" })).toBeVisible();
  await settle(page);
  await expect(page).toHaveScreenshot("action-agent-light.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("行动面零模型新建项目", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem("oc-cockpit:theme:v1", "light");
  });
  await page.goto("/?v=act");
  await page.getByRole("button", { name: "新建项目" }).click();
  await expect(page.getByRole("button", { name: "打开创建器" })).toBeVisible();
  await settle(page);
  await expect(page).toHaveScreenshot("action-project-create-light.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("行动面后台 idea 论证", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem("oc-cockpit:theme:v1", "light");
  });
  await page.goto("/?v=act");
  await page.getByRole("button", { name: "idea 论证" }).click();
  await expect(page.getByRole("region", { name: "后台 agent 对话" })).toBeVisible();
  await settle(page);
  await expect(page).toHaveScreenshot("action-idea-appraise-light.png", {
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

test("手机新建工作项表单", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/?v=runs");
  await page.getByRole("button", { name: "新建工作项" }).click();
  await settle(page);
  await expect(page).toHaveScreenshot("create-work-item-mobile.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

test("验收 WorkItem 的项目记忆候选", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => localStorage.setItem("oc-cockpit:theme:v1", "light"));
  await page.goto("/?v=runs&hist=1");
  await page.getByRole("button", { name: "沉淀为项目记忆" }).first().click();
  await settle(page);
  await expect(page).toHaveScreenshot("workitem-memory-candidate-light.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});

for (const viewport of [
  { name: "desktop", width: 1440, height: 900 },
  { name: "mobile", width: 390, height: 820 },
] as const) {
  test(`Card 按需详情与动作预览 · ${viewport.name}`, async ({ page }) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.addInitScript(() => localStorage.setItem("oc-cockpit:theme:v1", "light"));
    await page.route("**/api/board/card/312?board=one-creator", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "312", title: "dumper 接 usage 探头", assignee: "dev", status: "running",
          run_id: 9012, body: "只在点开后返回的 Card 正文。", result: null,
          parents: [{ id: "299", result: "上游已完成" }],
          comments: [{ author: "qa", body: "请补一条负例。" }], attachments: [],
        }),
      });
    });
    await page.goto("/?v=run&run=one-creator%2Fwi_fixture_projection-cockpit%3A312");
    await page.getByRole("button", { name: "查看 Card 详情:dumper 接 usage 探头" }).click();
    const dialog = page.getByRole("dialog", { name: "dumper 接 usage 探头" });
    await dialog.getByLabel("完成结果").fill("完成并通过验收");
    await dialog.getByRole("button", { name: "预览完成" }).click();
    await settle(page);
    await expect(page).toHaveScreenshot(`board-card-preview-${viewport.name}.png`, {
      mask: volatile(page),
      maskColor: "#808080",
    });
  });
}

test("窄屏行动面不把主区挤成窄条", async ({ page }) => {
  await page.setViewportSize({ width: 480, height: 820 });
  await page.goto("/?v=act");
  await expect(page.getByRole("region", { name: "后台 agent 对话" })).toBeVisible();
  await settle(page);
  await expect(page).toHaveScreenshot("action-narrow.png", {
    mask: volatile(page),
    maskColor: "#808080",
  });
});
