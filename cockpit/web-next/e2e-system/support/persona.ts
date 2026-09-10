import { expect, type Page } from "@playwright/test";

const SURFACE_READY_TIMEOUT = 30_000;

export const mode = process.env.OC_E2E_MODE ?? "contract";
export const persona = {
  user: process.env.OC_E2E_USER ?? "e2e-owner",
  password: process.env.OC_E2E_PASSWORD ?? "local-system-fixture-password",
  project: process.env.OC_E2E_PROJECT ?? "system-e2e",
} as const;

export async function authenticate(page: Page): Promise<void> {
  await page.getByLabel("用户名").fill(persona.user);
  await page.getByLabel("密码").fill(persona.password);
  await page.getByRole("button", { name: "进入 Cockpit" }).click();
  await expect(page.getByRole("navigation", { name: "业务导航" })).toBeVisible({ timeout: SURFACE_READY_TIMEOUT });
}

export async function enter(page: Page, href: string, ready: string | RegExp): Promise<void> {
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
