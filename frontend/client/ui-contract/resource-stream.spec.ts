import { expect, test } from "@playwright/test";
import { startResourceFixture } from "../host/ui-tests/resource-fixture.cjs";
import { mockDispatchApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "../../web/ui-contract/fixtures";

test("a real MCP owner write reaches Message within two seconds with no healthy-stream polling", async ({ page, context }) => {
  const fixture = await startResourceFixture();
  try {
    await context.addCookies([{ name: "oc_session", value: fixture.session, domain: "127.0.0.1",
      path: "/", httpOnly: true, secure: false, sameSite: "Lax" }]);
    await mockProbeApi(page);
    await mockM5Api(page);
    await mockM6TodayApi(page);
    await mockM6KnowledgeSystemApi(page);
    await mockDispatchApi(page);
    await page.unroute("**/v1/changes");
    await page.route("**/v1/actions", (route) => route.fulfill({
      json: { schema: "oc.actions/1", actions: [] },
    }));
    await page.route((url) => /\/v1\/(?:me|messages|attention|automation)(?:\/|$)/.test(url.pathname)
      && url.pathname !== "/v1/automation/schedules", async (route) => {
      const url = new URL(route.request().url());
      const response = await route.fetch({ url: `${fixture!.origin}${url.pathname}${url.search}` });
      await route.fulfill({ response });
    });
    await page.addInitScript((origin) => {
      const Original = window.EventSource;
      Object.assign(window, { fixtureStreamReady: 0 });
      window.EventSource = class extends Original {
        constructor(url: string | URL, options?: EventSourceInit) {
          super(new URL(String(url), location.href).pathname === "/v1/changes" ? `${origin}/v1/changes` : url, options);
          this.addEventListener("ready", () => {
            const state = window as Window & { fixtureStreamReady: number };
            state.fixtureStreamReady += 1;
          });
        }
      };
    }, fixture.origin);
    const reads: string[] = [];
    page.on("request", (request) => { if (new URL(request.url()).pathname.startsWith("/v1/")) reads.push(request.url()); });
    await page.goto("/cockpit?v=automation&automation_view=messages&f=all");
    await expect.poll(() => page.evaluate(() => (window as Window & { fixtureStreamReady: number }).fixtureStreamReady)).toBe(1);
    await expect(page.getByRole("heading", { name: "消息", exact: true })).toBeVisible();
    await expect(page.locator(".oc-sync-status")).toContainText("已同步");
    await page.waitForLoadState("networkidle");
    reads.length = 0;
    await page.waitForTimeout(16_000);
    expect(reads).toEqual([]);
    const key = "live-acceptance";
    const started = Date.now();
    const result = await fixture.publish(key);
    expect(result).toBeDefined();
    await expect(page.getByText(`MCP 实时消息 ${key}`, { exact: true }).first()).toBeVisible({ timeout: 2000 });
    expect(Date.now() - started).toBeLessThan(2000);
    expect(reads.some((url) => ["/v1/automation/messages", "/v1/attention"].includes(new URL(url).pathname))).toBe(true);
    await page.waitForLoadState("networkidle");
    reads.length = 0;
    await page.waitForTimeout(1100);
    expect(reads).toEqual([]);
  } finally {
    await page.close();
    await fixture.close();
  }
});
