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
assert.equal(maps.length, 0, "Distributable client must not contain source maps");

// The Vite plugin rejects Web module IDs while it still owns the complete
// module graph.  Post-build, use the non-secret manifest plus stable runtime
// selectors to prove that the shared kernel, Desktop shell and connection
// screen all reached the independent artifact without publishing source maps.
const manifestText = await readFile(resolve(dist, ".vite", "manifest.json"), "utf8");
assert.doesNotMatch(manifestText, /(?:^|[/\\])frontend[/\\]web(?:[/\\]|$)/, "Web dependency in build manifest");
assert.match(manifestText, /workspace\/src\//, "Shared product kernel missing");
const javascript = (await Promise.all(
  assets.filter((name) => name.endsWith(".js"))
    .map((name) => readFile(resolve(dist, "assets", name), "utf8")),
)).join("\n");
assert.match(javascript, /data-desktop-sidebar/, "Desktop shell missing");
assert.match(javascript, /data-connection-header/, "Connection screen missing");
assert.doesNotMatch(javascript, /sourceMappingURL\s*=\s*data:/i, "Inline source map in client artifact");
process.stdout.write("✓ independent Desktop artifact: no source maps or Web modules, shared kernel and client surfaces bundled\n");
