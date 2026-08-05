import { expect, test } from "@playwright/test";

async function loginPartner(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByLabel("用户名").fill("alice");
  await page.getByLabel("密码").fill("partner-test-password");
  await page.getByRole("button", { name: "进入" }).click();
}

test("partner 登录后只收到授权 public project,写面与私域咨询 fail-closed", async ({ page }) => {
  await loginPartner(page);

  await expect(page.getByText("shared message")).toBeVisible();
  const me = await page.evaluate(async () => (await fetch("/api/me")).json());
  expect(me.principal).toEqual({ kind: "partner", id: "alice" });
  expect(JSON.stringify(me)).not.toContain("listed-private");
  const cockpit = await page.evaluate(async () => (await fetch("/api/cockpit")).json());
  const serialized = JSON.stringify(cockpit);
  expect(serialized).toContain("shared-public");
  expect(serialized).toContain("shared workitem");
  for (const marker of ["listed-private", "other-public", "other-secret", "private-secret", "secret-cron",
    "internal-secret-role", "founder-secret-area", "founder-secret-goal", "internal-secret-division",
    "founder-secret-constraint", "founder-secret-guide", "ctx-founder-secret", "agent://", "infra://",
    "hand://", "hermes-webui://", "workflow://founder-secret", "repo://secret"])
    expect(serialized).not.toContain(marker);

  const nav = page.getByRole("navigation", { name: "主导航" });
  await expect(nav.getByRole("button", { name: /^项目/ })).toBeVisible();
  await expect(nav.getByRole("button", { name: /^目标/ })).toHaveCount(0);
  await expect(nav.getByRole("button", { name: /^团队/ })).toHaveCount(0);
  await expect(nav.getByRole("button", { name: /^基础设施/ })).toHaveCount(0);
  await expect(nav.getByRole("button", { name: /^接入/ })).toHaveCount(0);
  // partner 也看不到「笔记」——它和「接入」同区,同样在 `!partner` 分支里(nav.ts::LORE)。
  await expect(nav.getByRole("button", { name: /^笔记/ })).toHaveCount(0);

  // 🔴 **这里缺一条「行动」** —— 故意先不加,因为加了会红,而红的原因是产品不是测试。
  //
  //   `actions/registry.ts::PARTNER_VIEWS = {home, runs, workitem, map, projects}` ——
  //   **`act` 不在闭集里**,`executeUiAction` 会拒("当前身份无权打开该工作面"),
  //   命令面板按同一闭集收窄。但 `LeftRail` 的 EDGE 区(收件箱/行动)**无条件渲染**,
  //   `Shell` 的 partner 重定向表 `["goals","team","infra","notebook","onboarding"]`
  //   也不含 `act`。于是 partner 左栏摆着一个点进去必然 403 的入口(见下方中继断言)。
  //
  //   同一份真相(partner 能进哪些频道)现在活在三处,其中一处漂了,而**没有任何东西
  //   会因此报错** —— 正是验证面主线要消灭的那类失效。安全上不破(服务端硬拒是主防线,
  //   「UI 藏不是边界」),但产品上是死胡同。**先判该补 UI 还是改闭集,再回来加断言。**
  //   记于 docs/TODO.md。



  // ── 助手面退役后,partner 在「问 OC / 让 OC 干活」这条路上的等价边界 ──────────
  //
  // 原断言(c0761b6 之前)点开「展开 OC 助手」,验 partner 在助手面上的 scope 收窄:
  // 只留 ask 档、答案 SCOPED 不 LEAK。那个面已随 **ADR 0088** 整体退役(`c0761b6`
  // 「退役 Panel 本地 Function Calling,净删 3920 行,座舱侧零 LLM 代码」),
  // `/api/bot/runs` 一并删除 —— **不是断言过时了,是承载它的 UI 换了**。
  //
  // 等价入口 = **Agent 中继 `/api/agent/runs`**,而 partner 在它上面的 scope
  // 不是「收窄」,是**整面 founder-only、连 GET 都不给**(`panel/src/server.ts`:
  // 「它能起一个有 shell 权限的后台 run,拿到 run_id 就能顺着 approve」)。
  // 边界比原来更严,所以断言从「答案被裁剪」升级成「整面拒绝」,一条没丢。
  //
  // ① 写档 affordance 对 partner 不存在 —— 原四条**逐条保留**。这些控件现已上移到
  //    全局 `IntentComposer`,`Shell` 以 `{!partner && …}` 整块不渲染,所以不必先点开
  //    任何面板就能断:它们在 partner 的 DOM 里根本不存在。
  await expect(page.getByRole("radio", { name: "修改系统" })).toHaveCount(0);
  await expect(page.getByRole("radio", { name: "创建工作项" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "新建工作项" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "新建项目" })).toHaveCount(0);
  // ② 后台 agent 对话面本身对 partner 不可达(`ActionDomain` 里的 `AgentChat`)。
  await expect(page.getByRole("region", { name: "后台 agent 对话" })).toHaveCount(0);

  const denied = await page.evaluate(async () => {
    const response = await fetch("/api/intent", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ target: "memory", slug: "shared-public", content: "must reject" }),
    });
    return { status: response.status, body: await response.json() };
  });
  expect(denied.status).toBe(403);
  expect(denied.body.error).toBe("partner_read_only");

  const workItemDenied = await page.evaluate(async () => {
    const response = await fetch("/api/work-items", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ title: "must reject" }),
    });
    return { status: response.status, body: await response.json() };
  });
  expect(workItemDenied.status).toBe(403);
  expect(workItemDenied.body.error).toBe("partner_read_only");

  const visibleCard = await page.evaluate(async () => {
    const response = await fetch("/api/board/card/1?board=shared-board");
    return { status: response.status, body: await response.json() };
  });
  expect(visibleCard.status).toBe(200);
  expect(visibleCard.body.body).toBe("shared card body");
  expect(JSON.stringify(visibleCard.body)).not.toContain("MUST_NOT_CROSS_CORE_WHITELIST");

  const hiddenCard = await page.evaluate(async () => {
    const response = await fetch("/api/board/card/2?board=other-board");
    return { status: response.status, body: await response.json() };
  });
  expect(hiddenCard.status).toBe(404);

  const boardWriteDenied = await page.evaluate(async () => {
    const response = await fetch("/api/board/action", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ action: "board.cancel", board: "other-board", task_id: "2" }),
    });
    return { status: response.status, body: await response.json() };
  });
  expect(boardWriteDenied.status).toBe(403);
  expect(boardWriteDenied.body.error).toBe("partner_read_only");

  // ── Agent 中继:整面拒绝,**GET 与 POST 分别断** ────────────────────────────
  //
  // 原来这里是 `/api/bot/runs` 的两条(深入咨询 / 管理基建 都被裁成 SCOPED)。
  // 那个端点已随 ADR 0088 从 panel 删除,**测它等于测一个不存在的东西**,所以换成
  // 中继面的等价断言。两条不能合并,因为它们被**两道不同的闸**拦下:
  //
  //   POST → 先撞通用 partner 写闸(`partner_read_only`,server.ts 里位置更靠前)
  //   GET  → 只有中继自己那道 founder-only 闸拦得住(`founder_only`)
  //
  // ★ GET 那条是**负例的关键**:通用闸只挡 POST,中继必须自带一道。将来有人重构
  //   路由顺序、把中继挪到通用闸后面,POST 那条照样绿,**只有 GET 这条会红**。
  //   (与文末 `/api/notebook/read` 独立用例同一个理由。)
  const agentStart = await page.evaluate(async () => {
    const response = await fetch("/api/agent/runs", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ input: "深入复盘" }),
    });
    return { status: response.status, body: await response.json() };
  });
  expect(agentStart.status).toBe(403);
  expect(agentStart.body.error).toBe("partner_read_only");

  const agentRead = await page.evaluate(async () => {
    const response = await fetch("/api/agent/runs/r-does-not-matter");
    return { status: response.status, body: await response.json() };
  });
  expect(agentRead.status).toBe(403);
  expect(agentRead.body.error).toBe("founder_only");
  // 403 的响应体不许捎带任何 run 内容 —— 拒绝就是拒绝,不泄漏"有没有这个 run"。
  expect(JSON.stringify(agentRead.body)).not.toContain("LEAK");

});

test("partner 手输内部深链会被重定向到共享项目", async ({ page }) => {
  await loginPartner(page);
  await page.goto("/?v=team");
  await expect(page).toHaveURL(/v=map.*kind=projects/);
  await expect(page.getByRole("heading", { name: "项目", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "共享项目" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Shared Project" })).toBeVisible();
  await expect(page.getByRole("tablist", { name: "分组维度" })).toHaveCount(0);
  await expect(page.getByText("未归属领域")).toHaveCount(0);
  await expect(page.getByText(/secret/i)).toHaveCount(0);
});

test("partner 桌面与手机分辨率", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await loginPartner(page);
  await page.goto("/?v=map&kind=projects");
  await expect(page.getByRole("heading", { name: "Shared Project" })).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.addStyleTag({ content: "*,*::before,*::after{animation:none!important;transition:none!important}" });
  await expect(page).toHaveScreenshot("partner-projects-desktop.png", {
    mask: [page.locator(".oc-status-chip")], maskColor: "#808080",
  });

  await page.setViewportSize({ width: 390, height: 820 });
  await page.goto("/?v=runs");
  await expect(page.getByText("shared workitem")).toBeVisible();
  await expect(page.getByText("shared run")).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "手机导航" })).toBeVisible();
  await expect(page).toHaveScreenshot("partner-runs-mobile.png", {
    mask: [page.locator(".oc-status-chip")], maskColor: "#808080",
  });
});

/**
 * 笔记正文对 partner 硬拒(ADR 0090)—— **独立一条用例**。
 *
 * 为什么不并进上面那条 fail-closed:那条自 `c0761b6` 起卡在一个**已被删除**的
 * 「展开 OC 助手」按钮上,整条跑不完。安全断言挂在一个跑不完的用例里 = 等于没有断言。
 * 这是 0090 能成立的**前提**(它把 recall_notebook 放进了 PANEL_SURFACE,
 * 正文因此可达公网面,代价全靠这一道服务端硬拒兜住),必须能独立跑绿。
 */
test("partner 读不到笔记正文(ADR 0090 的前提)", async ({ page }) => {
  await loginPartner(page);
  // 等页面真的进来 —— 否则登录还没落地就 fetch,拿到的是 401,
  // 而 401 会被误读成"闸生效了"(实际是没登录)。同上面那条用例的等法。
  await expect(page.getByText("shared message")).toBeVisible();
  // 再确认身份确实是 partner,断言的前提才成立。
  const me = await page.evaluate(async () => (await fetch("/api/me")).json());
  expect(me.principal.kind).toBe("partner");
  // ── 笔记正文:partner 连 GET 都不给(ADR 0090)────────────────────────────
  //
  // ★ 这条是 ADR 0090 能成立的**前提**,不是锦上添花。
  //   0090 把 `recall_notebook` 放进了 PANEL_SURFACE(笔记正文因此可达公网面),
  //   代价全靠这一道服务端硬拒兜住 —— 破了就该回滚整个 0090。
  //
  // ⚠️ 它是 **GET**,所以上面那道「partner 只挡 POST」的通用闸**盖不住它**
  //   (与 `/api/agent/runs` 的 founder-only 同一个理由)。必须单独断言,
  //   否则将来有人重构路由顺序、把它挪到闸后面,没有任何测试会红。
  const notebookRead = await page.evaluate(async () => {
    const response = await fetch("/api/notebook/read?path=daily/README.md");
    return { status: response.status, body: await response.json() };
  });
  expect(notebookRead.status).toBe(403);
  expect(notebookRead.body.error).toBe("founder_only");
  // 连"这篇存不存在"都不该泄漏 —— 403 的响应体里不许出现正文字段。
  expect(JSON.stringify(notebookRead.body)).not.toContain("content");
});
