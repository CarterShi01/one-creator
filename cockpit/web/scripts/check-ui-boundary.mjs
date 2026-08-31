import { readFile, readdir } from "node:fs/promises";
import { extname, join, relative } from "node:path";

const root = new URL("../src", import.meta.url);
const allowedRoot = "ui/";
const violations = [];

async function visit(directory) {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) {
      await visit(path);
      continue;
    }
    if (![".ts", ".tsx"].includes(extname(entry.name))) continue;
    const source = await readFile(path, "utf8");
    if (!source.includes("react-aria-components")) continue;
    const local = relative(root.pathname, path).replaceAll("\\", "/");
    if (!local.startsWith(allowedRoot)) violations.push(local);
  }
}

await visit(root.pathname);

if (violations.length) {
  console.error("React Aria is an internal Cockpit Design System implementation detail.");
  console.error("Import from src/ui instead of react-aria-components in:");
  for (const file of violations) console.error(`- ${file}`);
  process.exitCode = 1;
} else {
  console.log("UI boundary check passed.");
}
