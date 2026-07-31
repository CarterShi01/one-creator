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