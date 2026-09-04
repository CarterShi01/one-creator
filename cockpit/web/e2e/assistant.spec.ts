import { expect, test, type Page } from "@playwright/test";

async function mockAssistant(page: Page, events: object[], status = "completed") {
  let turnStarted = false;
  await page.route("**/api/assistant/capabilities", (route) => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ ok: true, resident: true, capabilities: { features: { session_resources: true } } }),
  }));
  await page.route("**/api/assistant/components", (route) => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ owned: [], dependencies: [] }),
  }));
  await page.route("**/api/assistant/sessions", (route) => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ ok: true, sessions: { object: "list", data: [] } }),
  }));
  await page.route("**/api/assistant/sessions/oc_cockpit_test", (route) => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({
      ok: true,
      session: { session: {
        id: "oc_cockpit_test",
        messages: turnStarted ? [
          { role: "user", content: "请查询 OC 当前重点" },
          { role: "tool", content: "INTERNAL_CONTEXTURE_RESULT_MUST_NOT_RENDER_AS_USER" },
          { role: "assistant", content: String(
            (events.find((event) => (event as { event?: string }).event === "run.completed") as { output?: string } | undefined)?.output ?? "",
          ) },
        ] : [],
      } },
    }),
  }));
  await page.route("**/api/assistant/turns", async (route) => {
    const body = route.request().postDataJSON();
    expect(body.message).toBeTruthy();
    expect(body.profile).toBeUndefined();
    expect(body.toolsets).toBeUndefined();
    turnStarted = true;
    await route.fulfill({
      status: 201, contentType: "application/json",
      body: JSON.stringify({ ok: true, run_id: "run_test", session_id: "oc_cockpit_test", status: "running" }),
    });
  });
  await page.route("**/api/assistant/runs/run_test/events*", (route) => route.fulfill({
    status: 200, contentType: "text/event-stream",
    headers: { "cache-control": "no-store" },
    body: events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join(""),
  }));
  await page.route("**/api/assistant/runs/run_test", (route) => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ ok: true, run_id: "run_test", session_id: "oc_cockpit_test", status }),
  }));
}

test("一级助理承接 Resident Hermes 普通 Session，自动化不再单列", async ({ page }) => {
  await mockAssistant(page, [
    { event: "reasoning.available", event_id: "run_test:1", text: "先从 OC 发现相关能力。" },
    { event: "tool.started", event_id: "run_test:2", tool_call_id: "call-1", tool: "mcp_oc_app_contexture_discover", arguments: {}, arguments_chars: 2 },
    { event: "tool.completed", event_id: "run_test:3", tool_call_id: "call-1", tool: "mcp_oc_app_contexture_discover", output: { roles: [] }, output_chars: 12 },
    { event: "message.delta", event_id: "run_test:4", delta: "你好，我是常驻 Hermes。" },
    { event: "run.completed", event_id: "run_test:5", output: "你好，我是常驻 Hermes。" },
  ]);
  await page.goto("/");
  await page.getByRole("button", { name: "助理", exact: true }).first().click();
  await expect(page.getByRole("heading", { name: "助理" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "对话" })).toHaveAttribute("aria-selected", "true");
  await expect(page.locator(".oc-rail > .oc-rail-stack").getByText("自动化", { exact: true })).toHaveCount(0);

  const composer = page.getByRole("textbox", { name: "给 Resident Hermes 发消息" });
  await composer.fill("请查询 OC 当前重点");
  await composer.press("Enter");
  await expect(page).toHaveURL(/assistant_session=oc_cockpit_test/);
  await expect(page.getByText("你好，我是常驻 Hermes。")).toBeVisible();
  await expect(page.getByText("推理过程")).toBeVisible();
  await expect(page.getByText(/发现 OC 能力入口/)).toBeVisible();
  await page.getByText(/发现 OC 能力入口/).click();
  await expect(page.getByText(/mcp_oc_app_contexture_discover/)).toBeVisible();
  await expect(page.getByText(/发送内容 · 2 字符/)).toBeVisible();
  await expect(page.getByText("INTERNAL_CONTEXTURE_RESULT_MUST_NOT_RENDER_AS_USER")).toHaveCount(0);
  await expect(page.getByText(/普通原生 Session/)).toBeVisible();
});

test("旧发起和自动化链接稳定迁移到助理二级页", async ({ page }) => {
  await mockAssistant(page, []);
  await page.goto("/?v=cron");
  await expect(page).toHaveURL(/v=assistant/);
  await expect(page).toHaveURL(/assistant=automation/);
  await expect(page.getByRole("tab", { name: "自动化" })).toHaveAttribute("aria-selected", "true");

  await page.goto("/?v=act");
  await expect(page).toHaveURL(/v=assistant/);
  await expect(page).toHaveURL(/assistant=chat/);
  await expect(page.getByRole("tab", { name: "对话" })).toHaveAttribute("aria-selected", "true");
});

test("新会话立即退出历史读取且忽略旧请求的迟到结果", async ({ page }) => {
  await mockAssistant(page, []);
  await page.route("**/api/assistant/sessions", (route) => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ ok: true, sessions: { data: [{ id: "oc_cockpit_old", title: "旧会话" }] } }),
  }));
  await page.route("**/api/assistant/sessions/oc_cockpit_old", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 250));
    await route.fulfill({
      status: 200, contentType: "application/json",
      body: JSON.stringify({ session: { messages: [{ role: "assistant", content: "迟到的旧历史" }] } }),
    });
  });

  await page.goto("/?v=assistant");
  await expect(page.getByText("正在读取 Hermes 历史…")).toBeVisible();
  await page.getByRole("button", { name: "新会话" }).click();
  await expect(page.getByText("正在读取 Hermes 历史…")).toHaveCount(0);
  await expect(page.getByText("有什么需要我替你处理？")).toBeVisible();
  await page.waitForTimeout(350);
  await expect(page.getByText("迟到的旧历史")).toHaveCount(0);
});

test("组件投影失败时不把空白误报为没有组件", async ({ page }) => {
  await mockAssistant(page, []);
  await page.route("**/api/assistant/components", (route) => route.fulfill({
    status: 503, contentType: "application/json",
    body: JSON.stringify({ error: "operations_projection_unavailable" }),
  }));
  await page.goto("/?v=assistant&assistant=capabilities");
  await expect(page.getByText("会话 API 可用")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("组件状态暂不可用");
  await expect(page.getByText("Operations 声明中还没有 Hermes-owned 组件。")).toHaveCount(0);
  await expect(page.getByText("runtime descriptor 中还没有声明 Resident 依赖。")).toHaveCount(0);
});

test("390px 下助理仍可完成一次问答", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await mockAssistant(page, [
    { event: "message.delta", event_id: "run_test:1", delta: "移动端已收到。" },
    { event: "run.completed", event_id: "run_test:2", output: "移动端已收到。" },
  ]);
  await page.goto("/?v=assistant");
  const composer = page.getByRole("textbox", { name: "给 Resident Hermes 发消息" });
  await composer.fill("移动端问题");
  await composer.press("Enter");
  await expect(page.getByText("移动端已收到。")).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
