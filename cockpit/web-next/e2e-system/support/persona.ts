import { expect, type Page } from "@playwright/test";

// The isolated Panel tunnel is allowed 120 seconds for a cold OC App read.
// Wait beyond that boundary so the first attempt can finish and the visible
// recovery loop can make a fresh request instead of aborting it prematurely.
const SURFACE_READY_TIMEOUT = 150_000;
const CONNECTION_RECOVERY_ATTEMPTS = 3;

export const mode = process.env.OC_E2E_MODE ?? "contract";
export const persona = {
  user: process.env.OC_E2E_USER ?? "e2e-owner",
  password: process.env.OC_E2E_PASSWORD ?? "local-system-fixture-password",
  project: process.env.OC_E2E_PROJECT ?? "system-e2e",
} as const;

async function assertFounderSession(page: Page): Promise<void> {
  if (mode !== "full" || process.env.OC_E2E_REQUIRE_FOUNDER !== "1") return;
  const response = await page.context().request.get("/api/me");
  expect(response.ok(), "Founder session must reach the acceptance environment").toBeTruthy();
  const value = await response.json() as { authed?: boolean; principal?: { kind?: string; id?: string } | null };
  expect(value.authed, "online E2E requires an authenticated Founder").toBeTruthy();
  expect(value.principal?.kind, "online E2E must run as the Founder").toBe("founder");
  if (process.env.OC_E2E_FOUNDER_ID) expect(value.principal?.id).toBe(process.env.OC_E2E_FOUNDER_ID);
}

async function installSession(page: Page): Promise<void> {
  const token = process.env.OC_E2E_SESSION_TOKEN;
  const origin = process.env.OC_E2E_COCKPIT_ORIGIN;
  if (mode !== "full" || !token || !origin) return;
  await page.context().addCookies([{
    name: "oc_session",
    value: token,
    url: new URL(origin).origin,
    httpOnly: true,
    secure: new URL(origin).protocol === "https:",
    sameSite: "Lax",
  }]);
}

export async function authenticate(page: Page): Promise<void> {
  if (process.env.OC_E2E_SESSION_TOKEN) {
    throw new Error("Cockpit requested interactive login but Full was configured with session-token authentication");
  }
  await page.getByLabel("账号 ID").fill(persona.user);
  await page.getByLabel("密码").fill(persona.password);
  await page.getByRole("button", { name: "进入 Cockpit" }).click();
  await expect(page.getByRole("navigation", { name: "业务导航" })).toBeVisible({ timeout: SURFACE_READY_TIMEOUT });
}

export async function enter(page: Page, href: string, ready: string | RegExp): Promise<void> {
  await installSession(page);
  await assertFounderSession(page);
  const admission = page.getByLabel("账号 ID");
  const surface = page.getByRole("heading", { name: ready }).first();
  const reconnect = page.getByRole("button", { name: "重新连接" });
  const detectState = async (): Promise<"pending" | "surface" | "admission" | "connection"> => {
    if (await surface.isVisible().catch(() => false)) return "surface";
    if (await admission.isVisible().catch(() => false)) return "admission";
    if (await reconnect.isVisible().catch(() => false)) return "connection";
    return "pending";
  };

  for (let attempt = 1; attempt <= CONNECTION_RECOVERY_ATTEMPTS; attempt += 1) {
    try {
      if (attempt === 1) await page.goto(href, { waitUntil: "domcontentloaded" });
      else if (await reconnect.isVisible().catch(() => false)) await reconnect.click();
      else await page.reload({ waitUntil: "domcontentloaded" });
    } catch (error) {
      if (attempt === CONNECTION_RECOVERY_ATTEMPTS) throw error;
      continue;
    }

    try {
      await expect.poll(detectState, {
        timeout: SURFACE_READY_TIMEOUT,
        intervals: [500, 1_000, 2_000, 5_000],
        message: `等待 Cockpit 页面、登录页或可见的连接恢复入口：${String(ready)}`,
      }).not.toBe("pending");
    } catch (error) {
      if (attempt === CONNECTION_RECOVERY_ATTEMPTS) throw error;
      continue;
    }
    const state = await detectState();

    if (state === "surface") return;
    if (state === "admission") {
      if (process.env.OC_E2E_SESSION_TOKEN && attempt < CONNECTION_RECOVERY_ATTEMPTS) continue;
      await authenticate(page);
      try {
        await expect(surface).toBeVisible({ timeout: SURFACE_READY_TIMEOUT });
        return;
      } catch (error) {
        if (attempt === CONNECTION_RECOVERY_ATTEMPTS) throw error;
      }
      continue;
    }
  }

  throw new Error(`Cockpit connection did not recover after ${CONNECTION_RECOVERY_ATTEMPTS} visible reconnect attempts: ${String(ready)}`);
}
