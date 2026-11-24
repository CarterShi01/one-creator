// usage: node shoot.mjs [scheme-filter] [page-filter]
import { createRequire } from "node:module";
import { mkdirSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire("/home/kexing/one-creator/frontend/client/package.json");
const { chromium } = require("@playwright/test");
const [sf = "", pf = ""] = process.argv.slice(2);
const scale = Number(process.env.SCALE ?? 1);
const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: scale, locale: "zh-CN" });
const page = await context.newPage();
const shots = join(here, scale === 1 ? "shots" : "shots2x");
for (const s of readdirSync(join(here, "out")).filter((x) => x.includes(sf))) {
  mkdirSync(join(shots, s), { recursive: true });
  for (const f of readdirSync(join(here, "out", s)).filter((x) => x.includes(pf))) {
    await page.goto(`file://${join(here, "out", s, f)}`);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: join(shots, s, f.replace(".html", ".png")), ...(f.includes("-hover") ? { clip: { x: 0, y: 0, width: 1440, height: 330 } } : {}) });
  }
}
await browser.close();
console.log("shot");
