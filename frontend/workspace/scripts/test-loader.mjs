// Zero-dependency module resolution for running workspace TypeScript under
// `node --experimental-strip-types`: maps the tsconfig path aliases and the
// extension-less / `.js` relative imports that the bundler build accepts.
import { existsSync, statSync } from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = new URL("../", import.meta.url);
const aliases = [
  ["@oc/contract/", new URL("../contract/", root)],
  ["@frontend/frontend-core/", new URL("../frontend-core/src/", root)],
  ["@frontend/workspace/", new URL("src/", root)],
  ["@/", new URL("src/", root)],
];
const exact = new Map([
  ["@frontend/frontend-core", new URL("../frontend-core/src/index.ts", root)],
  ["@frontend/workspace", new URL("src/index.ts", root)],
]);

function isFile(url) {
  const path = fileURLToPath(url);
  return existsSync(path) && statSync(path).isFile();
}

function candidates(url) {
  const href = url.href;
  return [
    href,
    `${href}.ts`,
    href.endsWith(".js") ? `${href.slice(0, -3)}.ts` : null,
    `${href}/index.ts`,
  ].filter(Boolean).map((value) => new URL(value));
}

export async function resolve(specifier, context, next) {
  let target = exact.get(specifier) ?? null;
  if (!target) {
    for (const [prefix, base] of aliases) {
      if (specifier.startsWith(prefix)) { target = new URL(specifier.slice(prefix.length), base); break; }
    }
  }
  if (!target && (specifier.startsWith("./") || specifier.startsWith("../")) && context.parentURL?.startsWith("file:")) {
    target = new URL(specifier, context.parentURL);
  }
  if (target) {
    const found = candidates(target).find(isFile);
    if (found) return { url: pathToFileURL(fileURLToPath(found)).href, shortCircuit: true };
  }
  return next(specifier, context);
}
