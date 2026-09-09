import { expect, test, type Page, type TestInfo } from "@playwright/test";
import { writeFile } from "node:fs/promises";

const user = process.env.OC_E2E_USER ?? "e2e-owner";
const password = process.env.OC_E2E_PASSWORD ?? "local-system-fixture-password";
const project = process.env.OC_E2E_PROJECT ?? "system-e2e";
const mode = process.env.OC_E2E_MODE ?? "contract";

interface Step { step: string; at: string; page_url: string; visible: string }
interface RequestSummary { method: string; path: string; status: number }

function observe(page: Page, requests: RequestSummary[]): void {
  page.on("response", (response) => {
    const url = new URL(response.url());
    if (url.pathname.startsWith("/api/")) requests.push({
      method: response.request().method(), path: url.pathname, status: response.status(),
    });
  });
}

async function shot(page: Page, testInfo: TestInfo, steps: Step[], step: string, visible: string): Promise<void> {
  const filename = `${String(steps.length + 1).padStart(2, "0")}-${step}.png`;
  const path = testInfo.outputPath(filename);
  await page.screenshot({ path, fullPage: true });
  await testInfo.attach(filename, { path, contentType: "image/png" });
  steps.push({ step, at: new Date().toISOString(), page_url: page.url(), visible });
}

test("P06 登录失败、成功、退出与重新登录都由真实 Account 会话闭环", async ({ page }, testInfo) => {
  const steps: Step[] = [];
  const requests: RequestSummary[] = [];
  observe(page, requests);
  try {
    await test.step("错误凭据不会建立假会话", async () => {
      await page.goto(`/?v=map&kind=tasks&task_view=board&project=${encodeURIComponent(project)}`);
      await page.getByLabel("用户名").fill(user);
      await page.getByLabel("密码").fill("deliberately-wrong-fixture-password");
      const rejected = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/login");
      await page.getByRole("button", { name: "进入 Cockpit" }).click();
      expect((await rejected).status()).toBe(401);
      await expect(page.getByRole("alert")).toHaveText("用户名或密码不正确。");
      await expect(page.getByLabel("密码")).toHaveValue("");
      await shot(page, testInfo, steps, "rejected", "错误凭据被 Account 明确拒绝，页面仍在准入门");
    });

    await test.step("正确凭据恢复原始深链", async () => {
      await page.getByLabel("密码").fill(password);
      const accepted = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/login");
      await page.getByRole("button", { name: "进入 Cockpit" }).click();
      expect((await accepted).status()).toBe(200);
      await expect(page.getByRole("heading", { name: "任务看板" })).toBeVisible();
      await expect(page).toHaveURL(new RegExp(`project=${project}`));
      await shot(page, testInfo, steps, "accepted", "正确凭据进入 Cockpit 并恢复任务深链");
    });

    await test.step("退出立即回到准入门且刷新不能复活旧会话", async () => {
      const loggedOut = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/logout");
      await page.getByRole("button", { name: "退出", exact: true }).click();
      expect((await loggedOut).status()).toBe(200);
      await expect(page.getByLabel("用户名")).toBeVisible();
      await page.reload();
      await expect(page.getByLabel("用户名")).toBeVisible();
      await shot(page, testInfo, steps, "logged-out", "退出后的服务端会话失效，刷新仍停留在准入门");
    });

    await test.step("同一 Persona 可以重新登录", async () => {
      await page.getByLabel("用户名").fill(user);
      await page.getByLabel("密码").fill(password);
      await page.getByRole("button", { name: "进入 Cockpit" }).click();
      await expect(page.getByRole("heading", { name: "任务看板" })).toBeVisible();
      await shot(page, testInfo, steps, "reentered", "重新登录后再次看到原任务深链");
    });

    expect(requests).toEqual(expect.arrayContaining([
      expect.objectContaining({ method: "POST", path: "/api/login", status: 401 }),
      expect.objectContaining({ method: "POST", path: "/api/login", status: 200 }),
      expect.objectContaining({ method: "POST", path: "/api/logout", status: 200 }),
    ]));
  } finally {
    const path = testInfo.outputPath("timeline.json");
    await writeFile(path, `${JSON.stringify({
      schema_version: "oc.system-e2e-timeline/1", journey: "P06", mode, timeline: steps, transport: requests,
    }, null, 2)}\n`, "utf8");
    await testInfo.attach("timeline.json", { path, contentType: "application/json" });
  }
});
