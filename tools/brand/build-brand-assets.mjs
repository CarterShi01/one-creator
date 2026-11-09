// Writes every logo file that is derived from tools/brand/mark.mjs.
//
//   node tools/brand/build-brand-assets.mjs           write the SVG files
//   node tools/brand/build-brand-assets.mjs --check   fail if an SVG file is stale
//   node tools/brand/build-brand-assets.mjs --png     also render the PNG files
//
// PNG rendering needs a browser. It uses the Playwright already installed for
// the desktop client (frontend/client/host/node_modules) and the website's
// bundled display font, so run `npm ci` in official/site first.
import { readFile, rm, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { COLORS, socialCardSvg, tileSvg } from "./mark.mjs";

const repository = resolve(fileURLToPath(new URL("../..", import.meta.url)));

// A favicon is the rounded tile; the desktop icon keeps a little air around it;
// a maskable web-app icon fills its square and keeps the octopus in the safe centre.
export const svgAssets = {
  "official/site/public/favicon.svg": tileSvg(),
  "frontend/web/public/favicon.svg": tileSvg(),
  "frontend/client/host/assets/oc.svg": tileSvg({ inset: 1.6, radius: 14.4, scale: 0.68, size: 1024 }),
  "official/site/public/social-card.svg": socialCardSvg(),
};

const pngAssets = [
  { path: "frontend/client/host/assets/oc.png", svg: svgAssets["frontend/client/host/assets/oc.svg"], width: 1024, height: 1024, transparent: true },
  { path: "frontend/web/public/app-icon-512.png", svg: tileSvg({ radius: 0, scale: 0.6 }), width: 512, height: 512 },
  { path: "frontend/web/public/app-icon-192.png", svg: tileSvg({ radius: 0, scale: 0.6 }), width: 192, height: 192 },
  { path: "official/site/public/social-card.png", svg: socialCardSvg(), width: 1200, height: 630, font: true },
];

async function renderPngs() {
  const require = createRequire(resolve(repository, "frontend/client/host/package.json"));
  const { chromium } = require("playwright");
  const font = pathToFileURL(resolve(repository,
    "official/site/node_modules/@fontsource-variable/schibsted-grotesk/files/schibsted-grotesk-latin-wght-normal.woff2")).href;
  const browser = await chromium.launch({ headless: true });
  try {
    for (const asset of pngAssets) {
      const page = await browser.newPage({ viewport: { width: asset.width, height: asset.height }, deviceScaleFactor: 1 });
      const face = asset.font
        ? `@font-face{font-family:"Schibsted Grotesk Variable";src:url("${font}") format("woff2");font-weight:400 900}` : "";
      // The page is loaded from a file so that the bundled font may be read.
      const document = resolve(repository, "official/site", `.brand-render-${process.pid}.html`);
      await writeFile(document, `<!doctype html><meta charset="utf-8"><style>${face}html,body{margin:0;background:${asset.transparent ? "transparent" : COLORS.abyss}}svg{display:block;width:${asset.width}px;height:${asset.height}px}</style>${asset.svg}`);
      try {
        await page.goto(pathToFileURL(document).href);
        await page.evaluate(() => document.fonts.ready);
        if (asset.font && !(await page.evaluate(() => document.fonts.check('600 44px "Schibsted Grotesk Variable"')))) {
          throw new Error("The website display font did not load; run npm ci in official/site first.");
        }
        await page.screenshot({ path: resolve(repository, asset.path), omitBackground: Boolean(asset.transparent) });
      } finally {
        await rm(document, { force: true });
      }
      await page.close();
      process.stdout.write(`rendered ${asset.path}\n`);
    }
  } finally {
    await browser.close();
  }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const check = process.argv.includes("--check");
  const stale = [];
  for (const [path, content] of Object.entries(svgAssets)) {
    const file = resolve(repository, path);
    if (check) {
      if (await readFile(file, "utf8").catch(() => null) !== content) stale.push(path);
    } else {
      await writeFile(file, content);
      process.stdout.write(`wrote ${path}\n`);
    }
  }
  if (stale.length) {
    process.stderr.write(`Stale logo files (run node tools/brand/build-brand-assets.mjs): ${stale.join(", ")}\n`);
    process.exit(1);
  }
  if (!check && process.argv.includes("--png")) await renderPngs();
}
