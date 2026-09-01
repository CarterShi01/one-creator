import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { chromium } from "playwright";

const baseUrl = process.env.OC_UI_BASE_URL ?? "http://127.0.0.1:5199";
const outputDir = resolve(process.env.OC_UI_BASELINE_DIR ?? "../../output/playwright/cockpit-ui-baseline");
const executablePath = process.env.PLAYWRIGHT_MCP_EXECUTABLE_PATH;

const surfaces = [
  ["01-today", "/"],
  ["02-assistant-chat", "/?v=assistant&assistant=chat"],
  ["03-assistant-automation", "/?v=assistant&assistant=automation"],
  ["04-assistant-capabilities", "/?v=assistant&assistant=capabilities"],
  ["05-workbench-center", "/?v=workbench&workbench=center"],
  ["06-workbench-execution", "/?v=workbench&workbench=execution"],
  ["07-space-goals", "/?v=map&kind=goals"],
  ["08-space-projects", "/?v=map&kind=projects"],
  ["08a-project-overview", "/?v=map&kind=projects&obj=project%3Aalgorithm_practice"],
  ["08b-project-intent", "/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=intent"],
  ["08c-project-memory", "/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=memory"],
  ["08d-project-tasks", "/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work"],
  ["09-space-team", "/?v=map&kind=team"],
  ["09a-space-team-build", "/?v=map&kind=team&lens=build"],
  ["09b-space-team-review", "/?v=map&kind=team&lens=review"],
  ["09c-space-team-run", "/?v=map&kind=team&lens=run"],
  ["10-space-infra", "/?v=map&kind=infra"],
  ["10a-space-infra-layer", "/?v=map&kind=infra&axis=layer"],
  ["10b-space-infra-gap", "/?v=map&kind=infra&axis=gap"],
  ["10c-space-infra-backing", "/?v=map&kind=infra&axis=backing"],
  ["11-knowledge-memory", "/?v=memory&knowledge=memory"],
  ["12-knowledge-notebook", "/?v=notebook&knowledge=notebook"],
  ["13-system-connections", "/?v=onboarding&system=connections"],
  ["14-system-files", "/?v=onboarding&system=files"],
  ["15-system-health", "/?v=onboarding&system=health"],
  ["16-system-map", "/?v=onboarding&system=map"],
];

const allViewports = [
  ["desktop", { width: 1440, height: 960 }],
  ["tablet", { width: 1024, height: 820 }],
  ["mobile", { width: 390, height: 844 }],
];
const requestedViewports = new Set((process.env.OC_UI_VIEWPORTS ?? "desktop,tablet,mobile").split(","));
const viewports = allViewports.filter(([name]) => requestedViewports.has(name));
const themes = (process.env.OC_UI_THEMES ?? "light,dark").split(",").filter((theme) => theme === "light" || theme === "dark");

await mkdir(outputDir, { recursive: true });
const browser = await chromium.launch({ headless: true, ...(executablePath ? { executablePath } : {}) });

try {
  for (const theme of themes) {
    for (const [viewportName, viewport] of viewports) {
      const context = await browser.newContext({ viewport, colorScheme: theme });
      await context.addInitScript((nextTheme) => {
        localStorage.setItem("oc-cockpit:theme:v1", nextTheme);
        document.documentElement.dataset.theme = nextTheme;
      }, theme);
      const page = await context.newPage();

      for (const [surfaceName, pathname] of surfaces) {
        await page.goto(new URL(pathname, baseUrl).href, { waitUntil: "domcontentloaded" });
        await page.locator("main .ui-page-identity h1").waitFor({ state: "visible", timeout: 30_000 });
        await page.locator("main .ui-state-spinner").waitFor({ state: "detached", timeout: 20_000 }).catch(() => {});
        await page.waitForTimeout(surfaceName === "09-space-team" ? 2_500 : 700);
        await page.screenshot({
          path: resolve(outputDir, `${surfaceName}-${viewportName}-${theme}.png`),
          fullPage: true,
        });
      }

      await context.close();
    }
  }
} finally {
  await browser.close();
}

process.stdout.write(`Captured ${surfaces.length * viewports.length * themes.length} UI baselines in ${outputDir}\n`);
