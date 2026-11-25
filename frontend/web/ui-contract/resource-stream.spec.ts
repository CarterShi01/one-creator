import { expect, test } from "@playwright/test";
import { startResourceFixture } from "../../client/host/ui-tests/resource-fixture.cjs";
import { mockDispatchApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "./fixtures";

for (const phone of [false, true]) {
  test(`${phone ? "phone" : "Web"} receives real MCP facts within 2s without polling and recovers a disconnected gap`, async ({ page, context }, testInfo) => {
    test.setTimeout(90_000);
    if (phone) await page.setViewportSize({ width: 390, height: 844 });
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
      await page.route((url) => /\/v1\/(?:me|messages|attention|automation)(?:\/|$)/.test(url.pathname)
        && url.pathname !== "/v1/automation/schedules", async (route) => {
        const url = new URL(route.request().url());
        const response = await route.fetch({ url: `${fixture.origin}${url.pathname}${url.search}` });
        await route.fulfill({ response });
      });
      // Only redirect transport to the disposable owner; EventSource and SSE frames remain real.
      await page.addInitScript((origin) => {
        const Original = window.EventSource;
        const state = window as Window & { fixtureStreamReady: number };
        state.fixtureStreamReady = 0;
        window.EventSource = class extends Original {
          constructor(url: string | URL, options?: EventSourceInit) {
            super(new URL(String(url), location.href).pathname === "/v1/changes" ? `${origin}/v1/changes` : url, options);
            this.addEventListener("ready", () => { state.fixtureStreamReady++; });
          }
        };
      }, fixture.origin);
      const reads: string[] = [], writes: string[] = [];
      page.on("request", (request) => {
        if (!new URL(request.url()).pathname.startsWith("/v1/")) return;
        if (request.method() === "GET") reads.push(request.url());
        else writes.push(request.url());
      });
      await page.goto(phone ? "/m" : "/?v=automation&automation_view=messages&f=all");
      const readyCount = () => page.evaluate(() => (window as Window & { fixtureStreamReady: number }).fixtureStreamReady);
      await expect.poll(readyCount).toBeGreaterThan(0);
      await expect(page.getByRole("heading", { name: phone ? "等你" : "消息", exact: true })).toBeVisible();
      await page.waitForLoadState("networkidle");
      const before = await fixture.reads();
      expect(before._streams.active).toBe(1);
      const initialReady = await readyCount();
      reads.length = 0;
      await page.waitForTimeout(16_000);
      expect(reads).toEqual([]);
      expect(await fixture.reads()).toEqual(before);
      const key = phone ? "phone-live" : "web-live", started = Date.now();
      await fixture.publish(key, phone);
      await expect(page.getByText(`MCP 实时消息 ${key}`, { exact: true }).first()).toBeVisible({ timeout: 2000 });
      const liveWithinMs = Date.now() - started;
      expect(liveWithinMs).toBeLessThan(2000);
      expect(reads.some((url) => ["/v1/automation/messages", "/v1/attention"].includes(new URL(url).pathname))).toBe(true);
      await context.setOffline(true);
      await expect(page.locator(".oc-cache-status")).toContainText("当前离线");
      await expect(page.getByText(`MCP 实时消息 ${key}`, { exact: true }).first()).toBeVisible();
      await fixture.reset();
      await expect.poll(async () => (await fixture.reads())._streams.active).toBe(0);
      const missed = phone ? "phone-gap" : "web-gap";
      await fixture.publish(missed, phone);
      await expect(page.getByText(`MCP 实时消息 ${missed}`, { exact: true })).toHaveCount(0);
      await context.setOffline(false);
      await expect(page.getByText(`MCP 实时消息 ${missed}`, { exact: true }).first()).toBeVisible({ timeout: 10_000 });
      await expect.poll(readyCount).toBeGreaterThan(initialReady);
      expect(writes).toEqual([]);
      await testInfo.attach("client-first-live", { contentType: "application/json",
        body: Buffer.from(JSON.stringify({ client: phone ? "phone" : "web", liveWithinMs,
          healthyQuietMs: 16000, disconnectedGapRecovered: true, browserBusinessWrites: writes.length })) });
    } finally {
      await page.close();
      await fixture.close();
    }
  });
}
