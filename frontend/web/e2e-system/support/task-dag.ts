import { expect, type Locator, type Page } from "@playwright/test";
import { enter } from "./persona";

/**
 * The dependency graph is the second state of an opened Task (详情 | 依赖图 in
 * the main region's bar). `work_view=dag&task=<id>` is the graph; an older link
 * that adds `sel=<id>` opens that Task's detail. Treat the Task's state switch
 * plus the caller-provided business locator as readiness, retrying a bounded
 * number of times when the authority is late.
 */
export async function enterTaskDag(page: Page, href: string, businessReady: Locator): Promise<void> {
  for (let attempt = 1; attempt <= 4; attempt += 1) {
    await enter(page, href, /.+/);
    try {
      const state = new URL(href, "http://oc.invalid").searchParams.has("sel") ? "详情" : "依赖图";
      await expect(page.getByRole("navigation", { name: "任务的两种看法" }).getByRole("link", { name: state })).toHaveAttribute("aria-current", "page", { timeout: 30_000 });
      await expect(businessReady).toBeVisible({ timeout: 30_000 });
      return;
    } catch (error) {
      if (attempt === 4) throw error;
    }
  }
}
