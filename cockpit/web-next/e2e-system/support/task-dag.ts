import { expect, type Locator, type Page } from "@playwright/test";
import { enter } from "./persona";

/**
 * The Project title remains the page heading; DAG is a Work subview. Treat the
 * DAG region plus the caller-provided business locator as readiness and use
 * the visible reopen control between bounded attempts when authority is late.
 */
export async function enterTaskDag(page: Page, href: string, businessReady: Locator): Promise<void> {
  for (let attempt = 1; attempt <= 4; attempt += 1) {
    await enter(page, href, /.+/);
    try {
      await expect(page.getByRole("region", { name: "项目工作 · 执行 DAG" })).toBeVisible({ timeout: 30_000 });
      await expect(businessReady).toBeVisible({ timeout: 30_000 });
      return;
    } catch (error) {
      if (attempt === 4) throw error;
      const reopen = page.getByRole("button", { name: "打开执行 DAG" });
      if (await reopen.isVisible().catch(() => false)) await reopen.click().catch(() => undefined);
    }
  }
}
