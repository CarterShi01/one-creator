import { expect, test } from "@playwright/test";
import { createRequire } from "node:module";

const axe = createRequire(new URL("../../web/package.json", import.meta.url))("axe-core") as { source: string };

test("dialogs, menus, combinations, context actions and inline editing share accessible behavior", async ({ page }) => {
  await page.goto("/ui-contract/primitives.html");
  const trigger = page.getByRole("button", { name: "打开对话框" });
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "控件对话框" });
  await expect(dialog.getByRole("textbox", { name: "名称" })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(dialog.getByRole("button", { name: "关闭" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await page.getByRole("button", { name: "菜单", exact: true }).click();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toContainText("menu");
  await page.getByRole("button", { name: "右键目标" }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "右键选择" }).click();
  await expect(page.getByRole("status")).toContainText("context");
  await page.getByRole("button", { name: "编辑名称" }).click();
  await page.getByRole("textbox", { name: "名称" }).fill("取消的名称");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "编辑名称" })).toHaveText("原名称");
  await page.getByRole("checkbox", { name: "模拟保存失败" }).check();
  await page.getByRole("button", { name: "编辑名称" }).click();
  await page.getByRole("textbox", { name: "名称" }).fill("新的名称");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert")).toContainText("保存没有完成");
  await expect(page.getByRole("textbox", { name: "名称" })).toHaveValue("新的名称");
  await page.keyboard.press("Escape");
  await page.getByRole("checkbox", { name: "模拟保存失败" }).uncheck();
  await page.getByRole("button", { name: "编辑名称" }).click();
  await page.getByRole("textbox", { name: "名称" }).fill("新的名称");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "编辑名称" })).toHaveText("新的名称");
  const tree = page.getByRole("tree");
  await tree.getByRole("treeitem", { name: /条目 0$/ }).focus();
  await page.keyboard.press("ArrowDown");
  await expect(tree.getByRole("treeitem", { name: /条目 2$/ })).toBeFocused();
  await page.keyboard.press("End");
  await expect(tree.getByRole("treeitem", { name: /条目 999$/ })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toContainText("row-999");
});

test("the splitter resizes by keyboard and touch input gets stacked panels rather than a drag handle", async ({ page, browser }) => {
  await page.goto("/ui-contract/primitives.html");
  const primary = page.locator('[data-panel][id="primary"]');
  const before = (await primary.boundingBox())!.width;
  await page.getByRole("separator", { name: "调整验收分栏" }).focus();
  await page.keyboard.press("ArrowLeft");
  await expect.poll(async () => (await primary.boundingBox())!.width).toBeLessThan(before);
  const touch = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  try {
    const phone = await touch.newPage();
    await phone.goto(`${test.info().project.use.baseURL}/ui-contract/primitives.html`);
    await expect(phone.getByRole("separator")).toHaveCount(0);
    await expect(phone.locator(".oc-split-stack")).toBeVisible();
    expect(await phone.getByRole("button", { name: "打开对话框" }).evaluate((button) => button.getBoundingClientRect().height)).toBeGreaterThanOrEqual(44);
  } finally { await touch.close(); }
});

for (const theme of ["paper", "cool", "ink", "abyss"]) {
  test(`shared dialog semantics and contrast pass axe with the ${theme} palette`, async ({ page }) => {
    await page.goto("/ui-contract/primitives.html");
    await page.evaluate((value) => { document.documentElement.dataset.ocTheme = value; }, theme);
    await page.getByRole("button", { name: "打开对话框" }).click();
    await page.addScriptTag({ content: axe.source });
    const violations = await page.evaluate(async () => {
      const current = globalThis as typeof globalThis & { axe: { run: () => Promise<{ violations: { id: string; impact: string }[] }> } };
      return (await current.axe.run()).violations.map(({ id, impact }) => ({ id, impact }));
    });
    expect(violations).toEqual([]);
  });
}

for (const count of [1000, 10000]) {
  for (const mode of ["tree", "list"]) {
    test(`${mode} ${count} rows keep DOM bounded and continuous scrolling below 50ms long tasks`, async ({ page }) => {
      await page.goto(`/ui-contract/primitives.html?count=${count}`);
      if (mode === "list") {
        await page.getByRole("combobox", { name: "列表类型" }).click();
        await page.getByRole("option", { name: "列表", exact: true }).click();
      }
      const list = page.locator("[data-virtualized]");
      await expect(list).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      await expect.poll(() => list.locator("[data-virtual-index]").count()).toBeGreaterThan(5);
      const result = await list.evaluate(async (element) => {
        const durations: number[] = [];
        const observer = new PerformanceObserver((entries) => durations.push(...entries.getEntries().map((entry) => entry.duration)));
        observer.observe({ type: "longtask" });
        let maximumRows = 0;
        for (let frame = 0; frame < 120; frame++) {
          await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
          element.scrollTop = Math.round(frame / 119 * (element.scrollHeight - element.clientHeight));
          maximumRows = Math.max(maximumRows, element.querySelectorAll("[data-virtual-index]").length);
        }
        await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
        observer.disconnect();
        return { maximumRows, durations, top: element.scrollTop, total: element.scrollHeight };
      });
      console.info(JSON.stringify({ mode, count, ...result }));
      expect(result.maximumRows).toBeLessThan(80);
      expect(result.top).toBeGreaterThan(result.total / 2);
      expect(result.durations.filter((duration) => duration >= 50)).toEqual([]);
    });
  }
}
