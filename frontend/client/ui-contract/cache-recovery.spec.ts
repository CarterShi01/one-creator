import { expect, test, type Route } from "@playwright/test";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "../../web/ui-contract/fixtures";

for (const scenario of [
  { name: "消息", href: "/cockpit?v=automation&automation_view=messages&msg=msg_0123456789abcdef01234567", prefix: "hub", text: "决定是否调整动态规划训练配比" },
  { name: "项目", href: "/cockpit?v=projects&obj=project%3Aalgorithm_practice", prefix: "space", text: "建立可复盘的算法训练闭环。" },
  { name: "工作", href: "/cockpit?v=work&project=algorithm_practice", prefix: "work", text: "DP 状态定义复盘" },
]) {
  test(`persistent ${scenario.name} survives reload with every data response held and then offline`, async ({ page }) => {
    await mockProbeApi(page);
    await mockM5Api(page);
    await mockM6TodayApi(page);
    await mockM6KnowledgeSystemApi(page);
    await page.goto(scenario.href);
    await expect(page.getByText(scenario.text, { exact: true }).first()).toBeVisible();
    await expect.poll(() => page.evaluate((prefix) => new Promise<boolean>((resolve, reject) => {
      const request = indexedDB.open("oc-query-cache");
      request.onerror = () => reject(request.error);
      request.onsuccess = () => {
        const db = request.result;
        const read = db.transaction("queries").objectStore("queries").get("current");
        read.onsuccess = () => {
          resolve(read.result?.state?.client?.clientState?.queries.some((query: { queryKey: unknown[] }) => query.queryKey[0] === prefix) === true);
          db.close();
        };
        read.onerror = () => { reject(read.error); db.close(); };
      };
    }), scenario.prefix)).toBe(true);
    const held: Route[] = [];
    let offline = false;
    await page.route("**/v1/**", (route) => {
      if (offline) return route.abort("internetdisconnected");
      held.push(route);
    });
    let writes = 0;
    page.on("request", (request) => { if (!["GET", "HEAD"].includes(request.method())) writes += 1; });
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(page.getByText(scenario.text, { exact: true }).first()).toBeVisible();
    await expect.poll(() => held.length).toBeGreaterThan(0);
    await expect(page.locator(".oc-cache-status")).toContainText("正在核对账号");
    if (scenario.prefix === "message") {
      await page.getByRole("button", { name: "标记已读", exact: true }).click();
      await expect(page.getByRole("alert").filter({ hasText: "正在确认当前账号" })).toBeVisible();
      expect(writes).toBe(0);
    }
    offline = true;
    await Promise.all(held.map((route) => route.abort("internetdisconnected")));
    await expect(page.locator(".oc-cache-status")).toContainText("当前离线");
    await expect(page.getByText(scenario.text, { exact: true }).first()).toBeVisible();
    expect(writes).toBe(0);
  });
}
