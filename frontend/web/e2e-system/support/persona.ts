import { expect, type Page } from "@playwright/test";

// A cold OC App read in the isolated stack may take up to 120 seconds.
// Wait beyond that boundary so the first attempt can finish and the visible
// recovery loop can make a fresh request instead of aborting it prematurely.
const SURFACE_READY_TIMEOUT = 150_000;
const CONNECTION_RECOVERY_ATTEMPTS = 3;

export const mode = process.env.OC_E2E_MODE ?? "contract";
export const persona = {
  user: process.env.OC_E2E_PRINCIPAL_ID ?? "e2e-owner",
  project: process.env.OC_E2E_PROJECT ?? "system-e2e",
} as const;

export function privateWebHref(path: string): string {
  const origin = mode === "full"
    ? process.env.OC_E2E_COCKPIT_ORIGIN
    : `http://127.0.0.1:${process.env.OC_SYSTEM_E2E_WEB_PORT ?? "5394"}`;
  if (!origin) throw new Error("private Web origin is not configured");
  return new URL(path, origin).href;
}

async function assertFounderSession(page: Page): Promise<void> {
  if (mode !== "full" || process.env.OC_E2E_REQUIRE_FOUNDER !== "1") return;
  const response = await page.context().request.get("/v1/me");
  expect(response.ok(), "Founder session must reach the acceptance environment").toBeTruthy();
  const value = await response.json() as { authed?: boolean; principal?: { kind?: string; id?: string } | null };
  expect(value.authed, "online E2E requires an authenticated Founder").toBeTruthy();
  expect(value.principal?.kind, "online E2E must run as the Founder").toBe("founder");
  if (process.env.OC_E2E_FOUNDER_ID) expect(value.principal?.id).toBe(process.env.OC_E2E_FOUNDER_ID);
}

async function installSession(page: Page): Promise<void> {
  const token = process.env.OC_E2E_SESSION_TOKEN;
  const origins = mode === "full" ? [process.env.OC_E2E_COCKPIT_ORIGIN] : [
    `http://127.0.0.1:${process.env.OC_SYSTEM_E2E_DESKTOP_PORT ?? "5393"}`,
    `http://127.0.0.1:${process.env.OC_SYSTEM_E2E_WEB_PORT ?? "5394"}`,
  ];
  if (!token || origins.some((origin) => !origin)) return;
  await page.context().addCookies(origins.map((origin) => ({
    name: "oc_session",
    value: token,
    url: new URL(origin!).origin,
    httpOnly: true,
    secure: new URL(origin!).protocol === "https:",
    sameSite: mode === "full" ? "Lax" as const : "Strict" as const,
  })));
}

export async function authenticate(page: Page): Promise<void> {
  void page;
  throw new Error("system E2E requires a pre-issued WorkOS-backed Account session; local password login is retired");
}

function principalVerification(page: Page) {
  return page.waitForResponse((response) => response.request().method() === "GET"
    && new URL(response.url()).pathname === "/v1/me", { timeout: SURFACE_READY_TIMEOUT });
}

export async function reloadVerified(page: Page, options?: Parameters<Page["reload"]>[0]): Promise<void> {
  const verified = principalVerification(page);
  await page.reload(options);
  const response = await verified;
  expect(response.status(), "reload must verify the current Account before a write may follow").toBe(200);
}

export async function enter(page: Page, href: string, ready: string | RegExp): Promise<void> {
  await installSession(page);
  await assertFounderSession(page);
  const admission = page.getByRole("link", { name: "继续登录" });
  const surface = page.getByRole("heading", { name: ready }).first();
  const reconnect = page.getByRole("button", { name: "重新连接" });
  const detectState = async (): Promise<"pending" | "surface" | "admission" | "connection"> => {
    if (await surface.isVisible().catch(() => false)) return "surface";
    if (await admission.isVisible().catch(() => false)) return "admission";
    if (await reconnect.isVisible().catch(() => false)) return "connection";
    return "pending";
  };

  for (let attempt = 1; attempt <= CONNECTION_RECOVERY_ATTEMPTS; attempt += 1) {
    const verified = principalVerification(page).catch(() => null);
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

    if (state === "surface") {
      const response = await verified;
      if (!response || response.status() !== 200) {
        if (attempt === CONNECTION_RECOVERY_ATTEMPTS) throw new Error("Cockpit surface appeared before the current Account could be verified");
        continue;
      }
      return;
    }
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
