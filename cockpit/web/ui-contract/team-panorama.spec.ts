import { expect, test } from "@playwright/test";

test("Team 用一张可探索能力图统一 Role、Skill、Tool 与复用关系", async ({ page }) => {
  await page.goto("/?v=team");

  const tabs = page.getByRole("tablist", { name: "团队镜头" });
  await expect(tabs.getByRole("tab")).toHaveCount(4);
  await expect(tabs.getByRole("tab", { name: "能力全景", exact: true })).toBeVisible();
  await expect(tabs.getByRole("tab", { name: "构建", exact: true })).toBeVisible();
  await expect(tabs.getByRole("tab", { name: /^审核/ })).toBeVisible();
  await expect(tabs.getByRole("tab", { name: /^运行/ })).toBeVisible();

  await expect(page.getByText("41", { exact: true })).toBeVisible();
  await expect(page.getByText("17", { exact: true })).toBeVisible();
  await expect(page.getByText("78", { exact: true })).toBeVisible();
  await expect(page.getByText("159", { exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: /137 个节点、200 条关系/ })).toBeVisible();

  await page.getByText(/键盘可用节点索引/).click();
  const index = page.locator(".oc-team-node-index-list");
  await index.getByRole("button", { name: "role architect", exact: true }).click();
  const detail = page.getByLabel("architect 节点详情");
  await expect(detail.getByText("engineering", { exact: true })).toBeVisible();
  await expect(detail.getByText("Hand · claude-code", { exact: true })).toBeVisible();
  await expect(detail.getByRole("button", { name: /software-development/ })).toBeVisible();
  await expect(detail.getByRole("button", { name: /look-up-library-docs/ })).toBeVisible();

  await detail.getByRole("button", { name: /software-development/ }).click();
  const skill = page.getByLabel("software-development 节点详情");
  await expect(skill.getByText("9 Roles", { exact: true })).toBeVisible();
  await expect(skill.getByRole("button", { name: /architect/ })).toBeVisible();
  await expect(skill.getByRole("button", { name: /^dev$/ })).toBeVisible();
  await expect(skill.getByText("team/architect/software-development", { exact: true })).toBeVisible();
  await expect(skill.getByText("team/dev/software-development", { exact: true })).toBeVisible();

  await page.getByLabel("搜索团队").fill("software-development");
  await expect(page.getByText(/键盘可用节点索引 · 11/)).toBeVisible();
});

test("Team 审核把机器候选、学习候选与结构体检放在同一决策面", async ({ page }) => {
  await page.goto("/?v=team&lens=review");
  await expect(page.getByRole("heading", { name: "机器候选" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "候选与晋级" })).toBeVisible();
  await expect(page.getByText("/learn 产生可审提案；批准只授权后续 PR/apply。", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "结构体检" })).toBeVisible();
  await expect(page.getByLabel("搜索团队")).toHaveCount(0);
});

test("Team 构建与运行明确 Provider 边界", async ({ page }) => {
  await page.goto("/?v=team&lens=build");
  await expect(page.getByRole("tab", { name: "构建", exact: true })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByLabel("搜索团队")).toHaveCount(0);

  await page.goto("/?v=team&lens=run");
  await expect(page.getByRole("tab", { name: /^运行/ })).toHaveAttribute("aria-selected", "true");
});

test("Team Ops 复用 SkillOpt 原生 cron 且不暴露 adopt", async ({ page }) => {
  await page.route("**/api/space", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.team.portal.ops = {
      providers: [{
        name: "skillopt-sleep", kind: "internal-mcp-provider", status: "ready",
        capabilities: ["skill.evolve", "routine.daily"], authority_ceiling: "propose",
        scheduler: "cron", scheduler_available: true, adopt_exposed: false,
      }],
      tasksets: [{
        taskset_id: "tset_research", skill: "research", reviewed: true,
        reviewed_by: "founder", n_sessions: 3, task_count: 12,
      }],
      routines: [], runs: [],
      stats: { candidates: 0, active_routines: 0, reviewed_tasksets: 1 },
    };
    await route.fulfill({ response, contentType: "application/json", body: JSON.stringify(body) });
  });

  let requestBody: Record<string, unknown> | null = null;
  await page.route("**/api/team/ops/routines", async (route) => {
    requestBody = route.request().postDataJSON();
    await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ ok: true }) });
  });
  await page.goto("/?v=team&lens=run");
  await expect(page.getByText("Provider-native cron", { exact: true })).toBeVisible();
  await page.getByLabel("日程名称").fill("research-daily");
  await page.getByLabel("目标 Skill").selectOption("research");
  await page.getByLabel("已审核任务集").selectOption("tset_research");
  await page.getByRole("button", { name: "创建日程" }).click();
  await expect.poll(() => requestBody).not.toBeNull();
  expect(requestBody).toMatchObject({
    name: "research-daily", skill: "research", taskset_id: "tset_research",
    hour: 2, minute: 0,
  });

  await page.goto("/?v=team&lens=build");
  const status = page.getByLabel("优化 Provider 状态");
  await expect(status).toContainText("权限上限propose");
  await expect(status).toContainText("直接采纳未暴露");
});

test("Team 能力全景在窄屏不制造页面横向溢出", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/?v=team");
  await expect(page.getByRole("img", { name: /Team 能力全景/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});
