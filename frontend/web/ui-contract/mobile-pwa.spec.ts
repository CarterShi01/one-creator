import { expect, test } from "@playwright/test";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "./fixtures";

test("installed production phone shell cold-starts fully offline, shows cached facts, and cannot restore a different identity", async ({ context, page, baseURL }) => {
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page); await mockM6KnowledgeSystemApi(page);
  const text = "决定是否调整动态规划训练配比";
  await page.goto("/m");
  await expect(page.getByText(text, { exact: true })).toBeVisible();
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
  await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null)).toBe(true);
  await expect.poll(() => page.evaluate(() => new Promise<boolean>((resolve, reject) => {
    const request = indexedDB.open("oc-query-cache");
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const db = request.result, value = db.transaction("queries").objectStore("queries").get("current");
      value.onsuccess = () => { resolve(value.result?.state?.client?.clientState?.queries.some((query: { queryKey: unknown[] }) =>
        query.queryKey[0] === "hub" && query.queryKey[1] === "attention") === true); db.close(); };
      value.onerror = () => { reject(value.error); db.close(); };
    };
  }))).toBe(true);
  const cached = await page.evaluate(async () => (await Promise.all((await caches.keys()).map(async (key) =>
    (await (await caches.open(key)).keys()).map((request) => new URL(request.url).pathname)))).flat());
  expect(cached).toContain("/index.html");
  expect(cached.filter((path) => /^\/(?:v1|mcp|health|api)\//.test(path))).toEqual([]);
  expect(cached.filter((path) => /CockpitNextApplication|cytoscape|dispatch-surface/.test(path))).toEqual([]);
  await page.close();
  await context.setOffline(true);
  const offline = await context.newPage();
  let factsReturned = 0, writes = 0;
  offline.on("response", (response) => { if (new URL(response.url()).pathname.startsWith("/v1/") && response.ok()) factsReturned++; });
  offline.on("request", (request) => { if (!["GET", "HEAD"].includes(request.method())) writes++; });
  await offline.goto(`${baseURL}/m`, { waitUntil: "domcontentloaded" });
  await expect(offline.getByRole("heading", { name: "等你", exact: true })).toBeVisible();
  await expect(offline.getByText(text, { exact: true })).toBeVisible();
  await expect(offline.locator(".oc-cache-status")).toContainText("当前离线");
  expect(factsReturned).toBe(0);
  await offline.getByRole("button", { name: "标记已读", exact: true }).click();
  await expect(offline.getByRole("alert").filter({ hasText: "正在确认当前账号，操作尚未提交" })).toBeVisible();
  expect(writes).toBe(0);
  const nav = await offline.getByRole("navigation", { name: "主要导航" }).boundingBox();
  expect(nav!.y + nav!.height).toBeLessThanOrEqual(await offline.evaluate(() => window.innerHeight + 1));
  await context.clearCookies();
  await offline.reload({ waitUntil: "domcontentloaded" });
  await expect(offline.getByRole("heading", { name: "当前离线", exact: true })).toBeVisible();
  await expect(offline.getByText(text, { exact: true })).toHaveCount(0);
});
