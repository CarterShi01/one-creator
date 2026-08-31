import { writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { chromium } from "playwright";

const require = createRequire(import.meta.url);
const axePath = require.resolve("axe-core/axe.min.js");
const baseUrl = process.env.OC_UI_BASE_URL ?? "http://127.0.0.1:5199";
const reportPath = resolve(process.env.OC_UI_A11Y_REPORT ?? "../../output/playwright/cockpit-ui-a11y.json");
const executablePath = process.env.PLAYWRIGHT_MCP_EXECUTABLE_PATH;
const surfaces = [
  ["today", "/"],
  ["assistant-chat", "/?v=assistant&assistant=chat"],
  ["assistant-automation", "/?v=assistant&assistant=automation"],
  ["assistant-capabilities", "/?v=assistant&assistant=capabilities"],
  ["workbench-center", "/?v=workbench&workbench=center"],
  ["workbench-execution", "/?v=workbench&workbench=execution"],
  ["space-goals", "/?v=map&kind=goals"],
  ["space-projects", "/?v=map&kind=projects"],
  ["space-team", "/?v=map&kind=team"],
  ["space-infra", "/?v=map&kind=infra"],
  ["knowledge-memory", "/?v=memory&knowledge=memory"],
  ["knowledge-notebook", "/?v=notebook&knowledge=notebook"],
  ["system-connections", "/?v=onboarding&system=connections"],
  ["system-files", "/?v=onboarding&system=files"],
  ["system-health", "/?v=onboarding&system=health"],
  ["system-map", "/?v=onboarding&system=map"],
];

const browser = await chromium.launch({ headless: true, ...(executablePath ? { executablePath } : {}) });
const report = [];

try {
  for (const theme of ["light", "dark"]) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 960 }, colorScheme: theme });
    await context.addInitScript((nextTheme) => {
      localStorage.setItem("oc-cockpit:theme:v1", nextTheme);
      document.documentElement.dataset.theme = nextTheme;
    }, theme);
    const page = await context.newPage();

    for (const [surface, pathname] of surfaces) {
      await page.goto(new URL(pathname, baseUrl).href, { waitUntil: "domcontentloaded" });
      await page.locator("main .ui-page-identity h1").waitFor({ state: "visible", timeout: 30_000 });
      await page.locator("main .ui-state-spinner").waitFor({ state: "detached", timeout: 20_000 }).catch(() => {});
      await page.waitForTimeout(surface === "space-team" ? 2_500 : 500);
      await page.addScriptTag({ path: axePath });
      const result = await page.evaluate(async () => {
        const audit = await globalThis.axe.run(document);
        return audit.violations.map((violation) => ({
          id: violation.id,
          impact: violation.impact,
          help: violation.help,
          nodes: violation.nodes.map((node) => ({ target: node.target, html: node.html })),
        }));
      });
      report.push({ surface, theme, violations: result });
    }

    await context.close();
  }
} finally {
  await browser.close();
}

await writeFile(reportPath, `${JSON.stringify(report, null, 2)}\n`, "utf8");
const violationCount = report.reduce((sum, entry) => sum + entry.violations.length, 0);
process.stdout.write(`Audited ${report.length} surface/theme combinations: ${violationCount} violations\n`);
if (violationCount > 0) process.exitCode = 1;
