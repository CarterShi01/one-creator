import { expect, test } from "@playwright/test";

test("旧行动入口进入 Resident 助理，Agent 快捷动作成为普通 Session 提示", async ({ page }) => {
  const retiredCalls: string[] = [];
  await page.route("**/api/**", async (route) => {
    const url = route.request().url();
    if (url.includes("/api/sessions") || url.includes("/api/agent/runs")) retiredCalls.push(url);
    await route.continue();
  });
  await page.route("**/api/assistant/sessions", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({ ok: true, sessions: { data: [] } }),
  }));
  await page.route("**/api/assistant/capabilities", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({ ok: true, resident: true, capabilities: {} }),
  }));

  await page.goto("/?v=act");
  await expect(page).toHaveURL(/v=assistant/);
  await expect(page.getByRole("heading", { name: "助理" })).toBeVisible();
  await page.getByRole("button", { name: /idea 论证/ }).click();
  await expect(page.getByRole("textbox", { name: "给 Resident Hermes 发消息" }))
    .toHaveValue(/团队成员抛来一个 idea/);
  expect(retiredCalls).toEqual([]);
});

test("旧执行入口迁移到工作台执行台，且浏览器直连上游 origin", async ({ page }) => {
  const cockpitRuntimeCalls: string[] = [];
  await page.route("**/api/**", async (route) => {
    if (route.request().url().includes("runtime") || route.request().url().includes("omnigent")) {
      cockpitRuntimeCalls.push(route.request().url());
    }
    await route.continue();
  });
  await page.route("https://runtime.example.test/**", (route) => route.fulfill({
    status: 200,
    contentType: "text/html",
    body: "<!doctype html><title>Fixture Omnigent</title><main>fixture workbench</main>",
  }));

  await page.goto("/?v=runtime");
  await expect(page).toHaveURL(/v=workbench/);
  await expect(page).toHaveURL(/workbench=execution/);
  await expect(page.getByRole("heading", { level: 1, name: "工作台" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "执行台" })).toBeVisible();
  const frame = page.getByTitle("执行台");
  await expect(frame).toHaveAttribute("src", "https://runtime.example.test/");
  await expect(frame).toHaveAttribute("sandbox", /allow-scripts/);
  await expect(frame).toHaveAttribute("sandbox", /allow-same-origin/);
  await expect(page.getByRole("link", { name: "独立打开" })).toHaveAttribute(
    "href", "https://runtime.example.test/",
  );
  await expect(frame.contentFrame().getByText("fixture workbench")).toBeVisible();
  await expect(page.getByText("入口已载入 · runtime.example.test")).toBeVisible();
  expect(cockpitRuntimeCalls).toEqual([]);
});

test("手机工作台占满可用画布且不暴露第二套登录流程", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.route("https://runtime.example.test/**", (route) => route.fulfill({
    status: 200,
    contentType: "text/html",
    body: "<!doctype html><main>mobile workbench</main>",
  }));
  await page.goto("/?v=workbench&workbench=execution");
  const frame = page.getByTitle("执行台");
  await expect(frame).toBeVisible();
  const box = await frame.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.width).toBeGreaterThan(360);
  // 820px viewport minus the Cockpit top bar, work-domain tabs, execution
  // header, and mobile navigation leaves roughly 390px upstream.
  expect(box!.height).toBeGreaterThan(360);
  await expect(page.getByRole("link", { name: "独立打开" })).toHaveAttribute(
    "target", "_blank",
  );
  await expect(page.getByText(/首次使用或登录循环|完成登录/)).toHaveCount(0);
  expect(await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )).toBeLessThanOrEqual(1);
});

test("业务 deep-link 在浏览器中直达执行 Session", async ({ page }) => {
  const requests: string[] = [];
  await page.route("https://runtime.example.test/**", (route) => {
    requests.push(route.request().url());
    return route.fulfill({
      status: 200,
      contentType: "text/html",
      body: "<!doctype html><main>linked session</main>",
    });
  });
  await page.goto("/?v=workbench&workbench=execution&session=conv_linked-1");
  const frame = page.getByTitle("执行台");
  await expect(frame).toHaveAttribute(
    "src", "https://runtime.example.test/c/conv_linked-1",
  );
  await expect(page.getByRole("link", { name: "独立打开" })).toHaveAttribute(
    "href", "https://runtime.example.test/c/conv_linked-1",
  );
  await expect(frame.contentFrame().getByText("linked session")).toBeVisible();
  expect(requests.some((url) => url.endsWith("/c/conv_linked-1"))).toBe(true);
});
