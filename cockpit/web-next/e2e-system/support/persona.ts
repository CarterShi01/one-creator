import { expect, type Page } from "@playwright/test";

const SURFACE_READY_TIMEOUT = 30_000;

export const mode = process.env.OC_E2E_MODE ?? "contract";
export const persona = {
  user: process.env.OC_E2E_USER ?? "e2e-owner",
  password: process.env.OC_E2E_PASSWORD ?? "local-system-fixture-password",
  project: process.env.OC_E2E_PROJECT ?? "system-e2e",
} as const;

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
  await page.getByLabel("用户名").fill(persona.user);
  await page.getByLabel("密码").fill(persona.password);
  await page.getByRole("button", { name: "进入 Cockpit" }).click();
  await expect(page.getByRole("navigation", { name: "业务导航" })).toBeVisible({ timeout: SURFACE_READY_TIMEOUT });
}

export async function enter(page: Page, href: string, ready: string | RegExp): Promise<void> {
  await installSession(page);
  await page.goto(href);
  const admission = page.getByLabel("用户名");
  const surface = page.getByRole("heading", { name: ready }).first();
  await Promise.race([
    admission.waitFor({ state: "visible", timeout: SURFACE_READY_TIMEOUT }),
    surface.waitFor({ state: "visible", timeout: SURFACE_READY_TIMEOUT }),
  ]);
  if (await admission.isVisible()) await authenticate(page);
  await expect(surface).toBeVisible({ timeout: SURFACE_READY_TIMEOUT });
}
