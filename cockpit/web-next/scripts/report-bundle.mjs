import { readdir, stat } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";
import { readFile } from "node:fs/promises";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const dist = resolve(root, "dist");

async function filesBelow(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const groups = await Promise.all(entries.map(async (entry) => {
    const path = resolve(directory, entry.name);
    return entry.isDirectory() ? filesBelow(path) : [path];
  }));
  return groups.flat();
}

await stat(resolve(dist, "index.html"));
const files = (await filesBelow(dist)).filter((path) => /\.(?:js|css)$/.test(path));
const rows = [];
for (const path of files) {
  const content = await readFile(path);
  rows.push({
    file: path.slice(dist.length + 1),
    bytes: content.byteLength,
    gzip_bytes: gzipSync(content).byteLength,
  });
}
rows.sort((left, right) => right.gzip_bytes - left.gzip_bytes);
const totals = rows.reduce((value, row) => ({
  bytes: value.bytes + row.bytes,
  gzip_bytes: value.gzip_bytes + row.gzip_bytes,
}), { bytes: 0, gzip_bytes: 0 });

process.stdout.write(`${JSON.stringify({ generated_at: new Date().toISOString(), totals, files: rows }, null, 2)}\n`);
