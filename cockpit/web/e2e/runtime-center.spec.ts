import { expect, test } from "@playwright/test";

const runtimeCenter = {
  schema_version: "oc.runtime-center/3", observed_at: "2026-08-31T00:00:00Z", partial: false,
  summary: { automation_worker: "available", prefect: "available", automation_projects: 1,
    confirmed_workspaces: 1, available_runners: 1, total_runners: 1,
    online_hosts: 2, running_sessions: 1,
    waiting_human: 1, failed: 0 },
  worker: { availability: "available", observed_at: "2026-08-31T00:00:00Z",
    deployments: [], last_scan: null },
  sources: { prefect: { availability: "available", observed_at: "2026-08-31T00:00:00Z" } },
  projects: [{ project: "one-creator", enabled: true, max_concurrency: 2, revision: 1,
    workspace: { project: "one-creator", machine_ref: "machine://beijing",
      workspace: "/srv/one-creator", root_fingerprint: "a".repeat(64),
      verification: "confirmed", revision: 2 } }],
  runners: [{ runner_ref: "beijing-pi", name: "北京 Pi", machine_ref: "machine://beijing",
    hand: "pi", agent_ref: "agent://pi", status: "enabled", availability: "ready",
    availability_reasons: [], max_concurrency: 2, active_count: 1,
    resolved_host_ref: "host-bj", resolved_agent_harness: "pi", revision: 1 }],
  team: { profiles: [{ name: "automation-operator", hand: "pi", project: "*", description: "自动执行" }],
    hands: [{ name: "pi", display: "Pi", harnesses: ["pi"] }] },
  resources: { agents: [{ ref: "pi", name: "Pi HY3", harness: "pi", registered: true,
      routable: true, active: true }],
    hosts: [{ ref: "host-bj", name: "北京", status: "online", online: true,
      active_sessions: 1, waiting_human: 0 }], harnesses: [] },
  sessions: [{ ref: "session-1", title: "实现运行中心", status: "running", category: "running",
    agent_ref: "pi", host_ref: "host-bj", runner_online: true, host_online: true,
    pending_elicitations: 0, updated_at: 1,
    binding: { binding_id: "tsb_00000000000000000000000000000001", project: "one-creator",
      task_id: "30", origin: "automation", runner_ref: "beijing-pi" },
    attempt: { attempt_id: "pat_00000000000000000000000000000001", prefect_flow_run_ref: "flow-1",
      runner_ref: "beijing-pi", resolved_hand: "pi", resolved_machine_ref: "machine://beijing" } }],
};

test("运行中心展示资源并深链到同一个 Workbench Session", async ({ page }) => {
  await page.route("**/api/runtime-center", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(runtimeCenter),
  }));
  await page.goto("/?v=runtime-center");
  await expect(page).toHaveURL(/v=workbench/);
  await expect(page).toHaveURL(/workbench=center/);
  await expect(page.getByRole("heading", { name: "运行中心" })).toBeVisible();
  await expect(page.getByText("北京 Pi")).toBeVisible();
  await expect(page.getByText("实现运行中心")).toBeVisible();
  await page.getByRole("button", { name: "打开现场" }).click();
  await expect(page).toHaveURL(/v=workbench/);
  await expect(page).toHaveURL(/workbench=execution/);
  await expect(page).toHaveURL(/session=session-1/);
  await expect(page.getByText(/Project one-creator · Task #30/)).toBeVisible();
});

test("运行资源深链定位 Runner，并可进入精确 Project Task", async ({ page }) => {
  await page.route("**/api/runtime-center", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(runtimeCenter),
  }));
  await page.goto("/?v=workbench&workbench=center&runtime_resource=beijing-pi");
  await expect(page.locator("#runtime-resource-beijing-pi")).toBeFocused();
  await page.getByRole("link", { name: "one-creator #30" }).click();
  await expect(page).toHaveURL(/obj=project%3Aone-creator/);
  await expect(page).toHaveURL(/task=30/);
});

test("390px 运行中心没有页面级横向溢出", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 820 });
  await page.route("**/api/runtime-center", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(runtimeCenter),
  }));
  await page.goto("/?v=workbench&workbench=center");
  await expect(page.getByRole("heading", { name: "运行中心" })).toBeVisible();
  const layout = await page.evaluate(() => {
    const dimensions = (element: Element | null) => element instanceof HTMLElement
      ? { className: element.className, clientWidth: element.clientWidth, scrollWidth: element.scrollWidth,
        left: element.getBoundingClientRect().left, right: element.getBoundingClientRect().right,
        overflowX: getComputedStyle(element).overflowX }
      : null;
    const boxes = {
      html: dimensions(document.documentElement), body: dimensions(document.body),
      root: dimensions(document.getElementById("root")), layout: dimensions(document.querySelector(".oc-layout")),
      main: dimensions(document.querySelector(".oc-main")), page: dimensions(document.querySelector(".oc-page")),
    };
    window.scrollTo({ left: 10_000 });
    const scrollers = [...document.querySelectorAll<HTMLElement>(".oc-surface.overflow-x-auto")]
      .map((element) => ({ clientWidth: element.clientWidth, scrollWidth: element.scrollWidth,
        overflowX: getComputedStyle(element).overflowX }));
    return { pageScrollX: window.scrollX, bodyOverflowX: getComputedStyle(document.body).overflowX,
      viewportWidth: window.innerWidth, boxes, scrollers };
  });
  expect(layout.bodyOverflowX).toBe("hidden");
  expect(layout.pageScrollX, JSON.stringify(layout)).toBe(0);
  expect(layout.scrollers.some((item) => item.scrollWidth > item.clientWidth)).toBe(true);
  expect(layout.scrollers.every((item) => item.overflowX === "auto"
    && item.clientWidth <= layout.viewportWidth)).toBe(true);
});
