import { expect, type Locator, type Page } from "@playwright/test";
import { enter } from "./persona";

/**
 * The dependency graph is a Work subview (the 依赖图 tab of 工作). Treat the
 * current 依赖图 tab plus the caller-provided business locator as readiness and
 * use the visible reopen control between bounded attempts when authority is late.
 */
export async function enterTaskDag(page: Page, href: string, businessReady: Locator): Promise<void> {
  for (let attempt = 1; attempt <= 4; attempt += 1) {
    await enter(page, href, /.+/);
    try {
      await expect(page.getByRole("navigation", { name: "工作视图" }).getByRole("link", { name: "依赖图" })).toHaveAttribute("aria-current", "page", { timeout: 30_000 });
      await expect(businessReady).toBeVisible({ timeout: 30_000 });
      return;
    } catch (error) {
      if (attempt === 4) throw error;
      const reopen = page.getByRole("button", { name: "打开依赖图" });
      if (await reopen.isVisible().catch(() => false)) await reopen.click().catch(() => undefined);
    }
  }
}
