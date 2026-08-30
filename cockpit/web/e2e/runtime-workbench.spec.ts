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
    .toHaveValue(/创始人抛来一个 idea/);
  expect(retiredCalls).toEqual([]);
});

test("工作台只嵌入浏览器直连 Omnigent origin，不调用 Cockpit API", async ({ page }) => {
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
  await expect(page.getByRole("heading", { name: "Omnigent 工作台" })).toBeVisible();
  const frame = page.getByTitle("Omnigent 工作台");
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

test("手机工作台占满可用画布且保留顶层登录出口", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.route("https://runtime.example.test/**", (route) => route.fulfill({
    status: 200,
    contentType: "text/html",
    body: "<!doctype html><main>mobile workbench</main>",
  }));
  await page.goto("/?v=runtime");
  const frame = page.getByTitle("Omnigent 工作台");
  await expect(frame).toBeVisible();
  const box = await frame.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.width).toBeGreaterThan(360);
  // 820px viewport minus Cockpit top bar, Workbench login hint/header, and
  // mobile bottom navigation leaves roughly 498px for upstream content.
  expect(box!.height).toBeGreaterThan(450);
  await expect(page.getByRole("link", { name: "独立打开" })).toHaveAttribute(
    "target", "_blank",
  );
  await expect(page.getByText(/首次使用或登录循环/)).toBeVisible();
  expect(await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )).toBeLessThanOrEqual(1);
});

test("业务 deep-link 在浏览器中直达 Omnigent Session", async ({ page }) => {
  const requests: string[] = [];
  await page.route("https://runtime.example.test/**", (route) => {
    requests.push(route.request().url());
    return route.fulfill({
      status: 200,
      contentType: "text/html",
      body: "<!doctype html><main>linked session</main>",
    });
  });
  await page.goto("/?v=runtime&session=conv_linked-1");
  const frame = page.getByTitle("Omnigent 工作台");
  await expect(frame).toHaveAttribute(
    "src", "https://runtime.example.test/c/conv_linked-1",
  );
  await expect(page.getByRole("link", { name: "独立打开" })).toHaveAttribute(
    "href", "https://runtime.example.test/c/conv_linked-1",
  );
  await expect(frame.contentFrame().getByText("linked session")).toBeVisible();
  expect(requests.some((url) => url.endsWith("/c/conv_linked-1"))).toBe(true);
});
