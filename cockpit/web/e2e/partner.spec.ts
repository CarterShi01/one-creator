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



  // ⚠️ **本行及以下这段自 c0761b6 起就是坏的**(2026-08-03「退役 Panel 本地 Function Calling,
  //    净删 3920 行,座舱侧零 LLM 代码」)——「展开 OC 助手」这个按钮**已从 src/ 删除**,
  //    全仓只剩 e2e spec 还在找它(partner / breakpoints / ui-actions 三处)。
  //    与本轮(ADR 0090)无关,单独修;此处不顺手删,免得把「该测什么」一起删掉。
  await page.getByRole("button", { name: /展开 OC 助手/ }).click();
  await expect(page.getByText("共享范围 · Scoped Functions")).toBeVisible();
  await expect(page.getByRole("radio", { name: "修改系统" })).toHaveCount(0);
  await expect(page.getByRole("radio", { name: "创建工作项" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "新建工作项" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "新建项目" })).toHaveCount(0);
  await page.getByLabel("问系统").fill("共享项目现在怎样?");
  await page.getByRole("button", { name: "问", exact: true }).click();
  await expect(page.getByText("SCOPED", { exact: true })).toBeVisible();
  await expect(page.getByText("LEAK")).toHaveCount(0);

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

  const deepConsult = await page.evaluate(async () => {
    const response = await fetch("/api/bot/runs", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ question: "深入复盘", intent: "change" }),
    });
    return { status: response.status, body: await response.json() };
  });
  expect(deepConsult.status).toBe(201);
  expect(deepConsult.body.answer.text).toBe("SCOPED");
  expect(JSON.stringify(deepConsult.body)).not.toContain("LEAK");

  const infraManage = await page.evaluate(async () => {
    const response = await fetch("/api/bot/runs", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ question: "修改机器", intent: "manage-infra" }),
    });
    return { status: response.status, body: await response.json() };
  });
  expect(infraManage.status).toBe(201);
  expect(infraManage.body.answer.text).toBe("SCOPED");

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
