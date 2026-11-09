import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const repository = resolve(fileURLToPath(new URL("..", import.meta.url)));
const websiteCss = await readFile(resolve(repository, "official/site/src/styles.css"), "utf8");
const productCss = await readFile(resolve(repository, "frontend/workspace/src/design/styles/tokens.css"), "utf8");
const websiteMarkup = await readFile(resolve(repository, "official/site/index.html"), "utf8");
const productMark = await readFile(resolve(repository, "frontend/workspace/src/ui/primitives/BrandMark.tsx"), "utf8");
const productEntry = await readFile(resolve(repository, "frontend/workspace/src/platform/product-entry.ts"), "utf8");

const sharedTokens = [
  "--oc-brand-abyss",
  "--oc-brand-canvas",
  "--oc-brand-instrument",
  "--oc-brand-graphite",
  "--oc-brand-steel",
  "--oc-brand-rule",
  "--oc-brand-trace",
  "--oc-brand-trace-soft",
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

const canonicalPath = "M20 2.8v7M20 30.2v7M2.8 20h7M30.2 20h7M7.8 7.8l4.9 4.9M27.3 27.3l4.9 4.9M32.2 7.8l-4.9 4.9M12.7 27.3l-4.9 4.9";
if (!websiteMarkup.includes(canonicalPath) || !productMark.includes(canonicalPath)) {
  throw new Error("Website and product do not use the canonical ContextOctopus mark geometry");
}

const productPromise = "Keep the work. Change the agent.";
if (!websiteMarkup.includes(productPromise) || !productEntry.includes(productPromise)) {
  throw new Error("Website and product UI do not use the canonical ContextOctopus promise");
}

process.stdout.write("✓ ContextOctopus visual contract is aligned across Website and product UI\n");
