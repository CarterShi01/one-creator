import { expect, test } from "@playwright/test";

const revision = process.env.OC_NEXT_EXPECTED_REVISION;
if (!revision) throw new Error("OC_NEXT_EXPECTED_REVISION must identify the immutable public release under test");

test("public candidate preserves deep link, admission and PWA delivery policy", async ({ page, request }, testInfo) => {
  test.setTimeout(90_000);
  const consoleErrors: string[] = [];
  page.on("console", (message) => { if (message.type() === "error") consoleErrors.push(message.text()); });
  const deepLink = "/?v=agent&agent_view=connections&agent=agent-claude-studio";
  const response = await page.goto(deepLink, { waitUntil: "networkidle" });
  expect(response?.status()).toBe(200);
  await expect(page).toHaveTitle("ContextOctopus");
  await expect(page.locator('meta[name="oc-build-revision"]')).toHaveAttribute("content", revision);
  await expect(page).toHaveURL(new RegExp("agent_view=connections&agent=agent-claude-studio$"));
  await expect(page.getByText("ContextOctopus", { exact: true })).toBeVisible();
  await expect(page.getByLabel("账号 ID")).toBeVisible();
  expect(consoleErrors).toEqual([]);

  const layout = await page.evaluate(() => ({ width: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }));
  expect(layout.width, testInfo.project.name).toBeLessThanOrEqual(layout.client);

  const worker = await request.get("/sw.js");
  expect(worker.status()).toBe(200);
  expect(worker.headers()["content-type"]).toContain("application/javascript");
  expect(worker.headers()["cache-control"]).toContain("no-store");
  expect(worker.headers()["service-worker-allowed"]).toBe("/");
  const manifest = await request.get("/manifest.webmanifest");
  expect(manifest.status()).toBe(200);
  expect(manifest.headers()["content-type"]).toContain("application/manifest+json");

  const handbookIndex = await request.get("/handbook/");
  expect(handbookIndex.status()).toBe(200);
  expect(handbookIndex.headers()["content-type"]).toContain("text/html");
  const handbookIndexHtml = await handbookIndex.text();
  expect(handbookIndexHtml).toContain('data-oc-handbook="1"');
  expect(handbookIndexHtml).toContain("<h1>OC Handbook</h1>");
  expect(handbookIndexHtml).toContain(`name="oc-build-revision" content="${revision}"`);
  expect(handbookIndexHtml).not.toContain("90-product-review.html");

  const handbookChapter = await request.get("/handbook/06-daily-loop.html");
  expect(handbookChapter.status()).toBe(200);
  const handbookChapterHtml = await handbookChapter.text();
  expect(handbookChapterHtml).toContain("<h1>自动化：中控、消息与执行</h1>");
  expect(handbookChapterHtml).toContain('class="continuation-heading"');
  expect(handbookChapterHtml).toContain('href="07-plan-and-track-work.html"');

  const handbookManifest = await request.get("/handbook/manifest.json");
  expect(handbookManifest.status()).toBe(200);
  const handbookPublication = await handbookManifest.json();
  expect(handbookPublication.revision).toBe(revision);
  expect(handbookPublication.documents).toHaveLength(17);
  expect(handbookPublication.documents.every((document: { source: string }) =>
    !document.source.includes("90-product-review"))).toBe(true);

  const missingHandbookPage = await request.get("/handbook/__missing-public-release-page__.html");
  expect(missingHandbookPage.status()).toBe(404);
});
