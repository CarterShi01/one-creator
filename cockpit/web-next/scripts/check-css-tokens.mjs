import { readdir, readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const src = resolve(root, "src");
const externallyDefined = new Set([
  "--oc-native-safe-top",
  "--oc-native-safe-right",
  "--oc-native-safe-bottom",
  "--oc-native-safe-left",
]);

async function filesBelow(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const nested = await Promise.all(entries.map((entry) => {
    const target = resolve(directory, entry.name);
    return entry.isDirectory() ? filesBelow(target) : [target];
  }));
  return nested.flat();
}

const files = (await Promise.all([src, resolve(root, "../workspace/src"), resolve(root, "../desktop/src")].map(filesBelow)))
  .flat().filter((path) => path.endsWith(".css"));
const sources = await Promise.all(files.map(async (path) => ({ path, content: await readFile(path, "utf8") })));
const defined = new Set(externallyDefined);
for (const { content } of sources) {
  for (const match of content.matchAll(/(--oc-[\w-]+)\s*:/g)) defined.add(match[1]);
}

const violations = [];
for (const { path, content } of sources) {
  for (const match of content.matchAll(/var\((--oc-[\w-]+)/g)) {
    if (!defined.has(match[1])) violations.push(`${path.slice(root.length + 1)}: undefined token ${match[1]}`);
  }
}

if (violations.length) {
  process.stderr.write(`${[...new Set(violations)].map((item) => `✗ ${item}`).join("\n")}\n`);
  process.exitCode = 1;
} else {
  process.stdout.write("✓ Cockpit CSS token references are defined\n");
}
