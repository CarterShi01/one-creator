import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import {
  mockM5Api,
  mockM6KnowledgeSystemApi,
  mockM6TodayApi,
  mockReportedAutomationApi,
  mockM8OperationsApi,
  mockM9WorkbenchApi,
  mockProbeApi,
} from "./fixtures";

interface RouteFixture { readonly id: string; readonly input: string; readonly canonical: string; }

test.beforeEach(async ({ page }) => {
  // Keep the 37-route sweep deterministic when a deep-link object is not part
  // of the focused business fixtures below. Later, more-specific routes win.
  await page.route("**/api/**", (route) => route.fulfill({ status: 404, contentType: "application/json", body: "{}" }));
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM6TodayApi(page);
  await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page);
  await mockM8OperationsApi(page);
  await mockM9WorkbenchApi(page);
});

test("all stable routes support direct open, canonical migration and refresh", async ({ page }) => {
  const path = fileURLToPath(new URL("../migration/route-fixtures.json", import.meta.url));
  const routes = JSON.parse(await readFile(path, "utf8")) as { fixtures: RouteFixture[] };
  await page.goto("/");
  for (const fixture of routes.fixtures) {
    const moduleUrl = `/@fs/${fileURLToPath(new URL("../../workspace/src/routing/index.ts", import.meta.url)).replaceAll("\\", "/")}`;
    const result = await page.evaluate(async ({ input, moduleUrl }) => {
      window.history.replaceState(null, "", input);
      const { createBrowserRouteController } = await import(moduleUrl);
      const resolved = createBrowserRouteController().canonicalize();
      return { href: window.location.pathname + window.location.search, surface: resolved.surfaceId };
    }, { input: fixture.input, moduleUrl });
    expect(result.href, fixture.id).toBe(fixture.canonical);
  }
  // Refresh semantics are route-independent after canonicalization; exercise a
  // detail URL here while the pure codec test resolves all 37 Surface targets.
  await page.goto("/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305");
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page).toHaveURL(/ptab=work&task=305$/);
});

test("release shell remains usable at 200% effective scale and reduced motion", async ({ page }) => {
  await page.setViewportSize({ width: 640, height: 720 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/?v=onboarding&system=infra&axis=gap&q=超长中文基础设施诊断范围");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const result = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
    transition: getComputedStyle(document.querySelector("main")!).transitionDuration,
  }));
  expect(result.scrollWidth).toBeLessThanOrEqual(result.clientWidth);
  expect(["0s", "0.00001s", "1e-05s"]).toContain(result.transition);
});

test("ordinary cold and warm routes stay bounded and do not fetch the graph engine", async ({ page }) => {
  await page.goto("/", { waitUntil: "networkidle" });
  const cold = await page.evaluate(() => {
    const navigation = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming;
    return { domInteractive: navigation.domInteractive, load: navigation.loadEventEnd, resources: performance.getEntriesByType("resource").map((entry) => entry.name) };
  });
  expect(cold.domInteractive).toBeLessThan(10_000);
  expect(cold.load).toBeLessThan(10_000);
  expect(cold.resources.some((resource) => resource.includes("cytoscape"))).toBe(false);

  await page.goto("/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=resources", { waitUntil: "networkidle" });
  const warm = await page.evaluate(() => {
    const navigation = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming;
    const memory = (performance as Performance & { memory?: { usedJSHeapSize: number } }).memory;
    return { domInteractive: navigation.domInteractive, heap: memory?.usedJSHeapSize ?? null };
  });
  expect(warm.domInteractive).toBeLessThan(10_000);
  if (warm.heap !== null) expect(warm.heap).toBeLessThan(256 * 1024 * 1024);
});

test("keyboard focus enters and returns from mobile navigation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const more = page.getByRole("button", { name: "更多" });
  await more.focus();
  await more.press("Enter");
  const dialog = page.getByRole("dialog", { name: "更多产品入口" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("button", { name: "关闭更多产品入口" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(more).toBeFocused();
});
