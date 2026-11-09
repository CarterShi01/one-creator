import assert from "node:assert/strict";
import { readdir, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";

const dist = fileURLToPath(new URL("../dist", import.meta.url));
const html = await readFile(resolve(dist, "index.html"), "utf8");
assert.match(html, /(?:src|href)="\/assets\//);
assert.doesNotMatch(html, /_oc_desktop/);
assert.match(html, /name="oc-frontend-surface" content="desktop"/);
assert.doesNotMatch(html, /\/src\/|serviceWorker|frontend\/web\//);
const assets = await readdir(resolve(dist, "assets"));
const maps = assets.filter((name) => name.endsWith(".map"));
assert.ok(maps.length, "Independent build must provide source-map dependency evidence");
const sources = new Set();
for (const name of maps) {
  const map = JSON.parse(await readFile(resolve(dist, "assets", name), "utf8"));
  for (const source of map.sources) {
    assert.doesNotMatch(source, /(?:^|[/\\])frontend[/\\]web(?:[/\\]|$)/, `Web dependency in ${name}: ${source}`);
    sources.add(source);
  }
}
assert.ok([...sources].some((source) => source.includes("workspace/src/")), "Shared product kernel missing");
assert.ok([...sources].some((source) => source.includes("DesktopWorkspaceShell.tsx")), "Desktop shell missing");
assert.ok([...sources].some((source) => source.includes("ConnectionApplication.tsx")), "Connection screen missing");
process.stdout.write(`✓ independent Desktop artifact: ${sources.size} mapped sources, no Web modules, bundled for the oc-app protocol\n`);
