import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { svgAssets } from "./brand/build-brand-assets.mjs";
import { MARK } from "./brand/mark.mjs";

const repository = resolve(fileURLToPath(new URL("..", import.meta.url)));
const read = (path) => readFile(resolve(repository, path), "utf8");
const websiteCss = await read("official/site/src/styles.css");
const productCss = await read("frontend/workspace/src/design/styles/tokens.css");
const websiteMarkup = await read("official/site/index.html");
const productEntry = await read("frontend/workspace/src/platform/product-entry.ts");

const sharedTokens = [
  "--oc-brand-abyss",
  "--oc-brand-canvas",
  "--oc-brand-instrument",
  "--oc-brand-graphite",
  "--oc-brand-steel",
  "--oc-brand-rule",
  "--oc-brand-trace",
  "--oc-brand-trace-soft",
  "--oc-brand-trace-bright",
  "--oc-brand-pulse",
];

function tokenValue(source, token, file) {
  const match = source.match(new RegExp(`${token.replaceAll("-", "\\-")}\\s*:\\s*([^;]+);`, "i"));
  if (!match?.[1]) throw new Error(`${file} does not define ${token}`);
  return match[1].trim().toLowerCase();
}

for (const token of sharedTokens) {
  const websiteValue = tokenValue(websiteCss, token, "official/site/src/styles.css");
  const productValue = tokenValue(productCss, token, "frontend/workspace/src/design/styles/tokens.css");
  if (websiteValue !== productValue) {
    throw new Error(`${token} drifted: Website=${websiteValue}, product=${productValue}`);
  }
}

// One logo everywhere. Files that draw the octopus themselves must repeat the
// geometry of tools/brand/mark.mjs exactly; files generated from it must be current.
const drawsTheLogo = [
  "frontend/workspace/src/ui/primitives/BrandMark.tsx",
  "frontend/web/index.html",
  "frontend/client/index.html",
  "frontend/web/scripts/build-handbook.mjs",
  "official/site/index.html",
  "official/site/privacy.html",
  "official/site/account/Mark.tsx",
];
const pulse = new RegExp(`cx="${MARK.pulse.cx}" cy="${MARK.pulse.cy}" r="${MARK.pulse.r}"`);
for (const path of drawsTheLogo) {
  const source = await read(path);
  if (!source.includes(MARK.body) || !source.includes(MARK.arms) || !pulse.test(source)
      || !/stroke-?[wW]idth="5\.4"/.test(source) || !source.includes(`viewBox="${MARK.viewBox}"`)) {
    throw new Error(`${path} does not draw the ContextOctopus logo defined in tools/brand/mark.mjs`);
  }
}
for (const [path, expected] of Object.entries(svgAssets)) {
  if (await read(path) !== expected) {
    throw new Error(`${path} is stale; run node tools/brand/build-brand-assets.mjs`);
  }
}
// Marks that were used before the octopus must not come back anywhere a person can see.
const retiredMarks = ["M20 2.8v7M20 30.2v7", "PRODUCT_MARK", 'class="brand-mark">CO<'];
const mustNotUseRetiredMarks = [
  ...drawsTheLogo,
  "frontend/workspace/src/platform/product-entry.ts",
  "frontend/workspace/src/app/navigation/ApplicationNavigation.tsx",
  "frontend/client/src/connection/ConnectionApplication.tsx",
  "frontend/web/src/mobile-next/MobileNextApplication.tsx",
  "frontend/web/src/app/setup/DeviceSetupApplication.tsx",
  ...Object.keys(svgAssets),
];
for (const path of mustNotUseRetiredMarks) {
  const source = await read(path);
  const found = retiredMarks.find((mark) => source.includes(mark));
  if (found) throw new Error(`${path} still uses a retired mark (${found})`);
}

const productPromise = "Keep the work. Change the agent.";
if (!websiteMarkup.includes(productPromise) || !productEntry.includes(productPromise)) {
  throw new Error("Website and product UI do not use the canonical ContextOctopus promise");
}

process.stdout.write("✓ ContextOctopus visual contract is aligned across Website and product UI (tokens, one logo, promise)\n");
