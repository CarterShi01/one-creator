import { expect, test, type Page } from "@playwright/test";

/**
 * Visual regression coverage, owning appearance — structure is owned by
 * the breakpoints spec.
 *
 * Why masking is required: the page carries elements that drift with
 * time, a relative timestamp in the status chip, and the trend line, which
 * depends on locally observed history. Without masking them, the gate
 * would fail every single day, and a gate that's always red is the same as
 * no gate at all — people start habitually ignoring it, and real
 * regressions get ignored right along with it. This is the most common way
 * a regression suite dies.
 *
 * First run: generate a baseline with the update-snapshots flag, and
 * commit the baseline to git. A baseline will drift after a machine or
 * browser major-version change — when that happens, look at the diff by
 * eye first, then update; never update blindly.
 */

/** Regions that drift with time, masked out during screenshots. */
function volatile(page: Page) {
  return [page.locator(".oc-status-chip"), page.locator(".oc-spark")];
}

async function settle(page: Page) {
  // waits for the font to actually render — otherwise the first frame
  // uses a fallback font and every measured width comes out wrong
  await page.evaluate(() => document.fonts.ready);
  // animations are disabled, avoiding a screenshot caught mid-transition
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
      // theme is read from local storage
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
