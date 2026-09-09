import { expect, test } from "@playwright/test";

test.skip(process.env.OC_UI_CONTRACT_WORKBENCH_SSO !== "1", "requires the explicit Workbench SSO server mode");

test("首次进入执行台自动完成顶层身份交接并恢复原 deep-link", async ({ page }) => {
  test.setTimeout(60_000);
  await page.goto("/");
  const cockpitOrigin = new URL(page.url()).origin;
  const topLevelRequests: string[] = [];
  const topLevelNavigations: string[] = [];
  let panelRedirect = "";

  page.on("request", (request) => {
    if (request.isNavigationRequest() && request.frame() === page.mainFrame()) {
      topLevelRequests.push(request.url());
    }
  });
  page.on("framenavigated", (frame) => {
    if (frame === page.mainFrame()) topLevelNavigations.push(frame.url());
  });
  // Chromium does not expose a cross-origin request created by a routed 302 to
  // Playwright routing. Fetch the real Panel response, then cross the mocked
  // origin with an equivalent top-level navigation so both boundaries remain tested.
  await page.route("**/api/workbench/auth/start", async (route) => {
    const response = await route.fetch({ maxRedirects: 0 });
    expect(response.status()).toBe(302);
    panelRedirect = response.headers().location ?? "";
    expect(panelRedirect).toMatch(/^https:\/\/runtime\.example\.test\/auth\/login\?/);
    return route.fulfill({
      status: 200,
      contentType: "text/html",
      body: `<script>location.replace(${JSON.stringify(panelRedirect)})</script>`,
    });
  });
  await page.route(/^https:\/\/runtime\.example\.test\/auth\/login(?:\?|$)/, (route) => {
    return route.fulfill({
      status: 200,
      contentType: "text/html",
      body: `<script>location.replace(${JSON.stringify(`${cockpitOrigin}/?omnigent_auth=complete`)})</script>`,
    });
  });
  await page.route("https://runtime.example.test/c/conv_linked-1", (route) => route.fulfill({
    status: 200,
    contentType: "text/html",
    body: "<!doctype html><main>authenticated execution session</main>",
  }));

  await page.goto("/?v=workbench&workbench=execution&session=conv_linked-1&project=one-creator&task=7");

  await expect.poll(
    () => topLevelNavigations.some((url) => url.includes("omnigent_auth=complete")),
    { timeout: 30_000 },
  ).toBe(true);
  await expect.poll(() => page.url(), { timeout: 30_000 })
    .toMatch(/v=workbench.*session=conv_linked-1/);
  await expect(page.getByTitle("执行台").contentFrame().getByText("authenticated execution session"))
    .toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/用户名|密码|完成登录/)).toHaveCount(0);
  expect(topLevelRequests.some((url) => url.includes("/api/workbench/auth/start"))).toBe(true);
  expect(topLevelRequests.some((url) => url.includes("return_to=%2Fauth%2Foc-complete"))).toBe(true);
  expect(panelRedirect).toContain("return_to=%2Fauth%2Foc-complete");
});

test("已完成交接的同一标签页再次进入执行台不重复跳转", async ({ page }) => {
  await page.addInitScript(() => {
    window.sessionStorage.setItem("oc:workbench-sso:ready-at", String(Date.now()));
  });
  let handoffs = 0;
  await page.route("**/api/workbench/auth/start", (route) => {
    handoffs += 1;
    return route.abort();
  });
  await page.route("https://runtime.example.test/**", (route) => route.fulfill({
    status: 200,
    contentType: "text/html",
    body: "<!doctype html><main>ready workbench</main>",
  }));

  await page.goto("/?v=workbench&workbench=execution");
  await expect(page.getByTitle("执行台").contentFrame().getByText("ready workbench")).toBeVisible();
  expect(handoffs).toBe(0);
});
