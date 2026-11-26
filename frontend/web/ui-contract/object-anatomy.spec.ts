import { expect, test, type Locator, type Page } from "@playwright/test";
import {
  mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi, mockReportedAutomationApi,
} from "./fixtures";

/*
 * The four resource pages read one way (resource-experience spec 18.4): the object
 * beside the explorer is the same anatomy, and a row that does something answers
 * the pointer exactly as the explorer tree does.
 */
test.beforeEach(async ({ page }) => {
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page); await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
  await page.setViewportSize({ width: 1440, height: 900 });
});

const OBJECTS: readonly { readonly name: string; readonly open: (page: Page) => Promise<void>; readonly row: string }[] = [
  { name: "项目", open: (page) => page.goto("/cockpit?v=projects&obj=project%3Aalgorithm_practice").then(() => undefined), row: ".oc-project-files .oc-object-row" },
  { name: "团队", open: (page) => page.goto("/cockpit?v=team&obj=role%3Aoperator").then(() => undefined), row: ".oc-team-capability summary" },
  { name: "Agent", open: (page) => page.goto("/cockpit?v=agent&agent=agent-claude-studio").then(() => undefined), row: "" },
  { name: "工作", open: async (page) => {
    await page.goto("/cockpit?v=work&project=algorithm_practice");
    await page.locator(".oc-work-card").first().click();
  }, row: ".oc-m5-task-context summary" },
];

const style = (locator: Locator, property: string) => locator.evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);

test("the four objects share one anatomy and one row response", async ({ page }) => {
  const seen: { name: string; title: string; label: string; treeHover: string; rowHover: string | null }[] = [];
  for (const object of OBJECTS) {
    await object.open(page);
    const article = page.locator("article.oc-object");
    await expect(article, object.name).toBeVisible();
    const head = article.locator(".oc-object__head");
    await expect(head.locator(".oc-object__title h1"), object.name).toBeVisible();
    // The state is a dot and a word, never a pill.
    await expect(head.locator(".oc-object__title .oc-status"), object.name).toHaveCount(1);
    await expect(head.locator(".oc-object__facts dt").first(), object.name).toBeVisible();
    const tree = page.locator(".oc-accessible-tree__row > [role=treeitem]:not([aria-selected=true])").first();
    await tree.hover();
    await page.waitForTimeout(300); // past the hover transition
    const treeHover = await style(tree, "background-color");
    let rowHover: string | null = null;
    if (object.row) {
      const row = page.locator(object.row).first();
      await row.hover();
      await page.waitForTimeout(300);
      await expect.poll(() => style(row, "background-color"), { message: object.name }).toBe(treeHover);
      rowHover = await style(row, "background-color");
    }
    seen.push({
      name: object.name,
      title: await style(head.locator("h1"), "font-size"),
      label: await style(head.locator(".oc-object__facts dt").first(), "color"),
      treeHover, rowHover,
    });
  }
  // One title size, one label colour across the four.
  expect(new Set(seen.map((item) => item.title)).size, JSON.stringify(seen)).toBe(1);
  expect(new Set(seen.map((item) => item.label)).size, JSON.stringify(seen)).toBe(1);
});

test("a card and its page say the state with the same dot and word", async ({ page }) => {
  // Agent has no wall (a person has a handful); a team member shows the same rule.
  await page.goto("/cockpit?v=team");
  const card = page.locator(".oc-card", { hasText: "operator" }).first();
  const word = (await card.locator(".oc-card__state").innerText()).trim();
  await expect(card.locator(".oc-card__state")).toHaveClass(/oc-status/);
  await card.click();
  await expect(page.locator(".oc-object__title .oc-status")).toHaveText(word);
});
