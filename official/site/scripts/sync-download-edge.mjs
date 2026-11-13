import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { validateReleaseDescriptor } from "../src/release-contract.js";
import { updateMetadataPath } from "./update-metadata.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));
const begin = "# BEGIN OC GENERATED DOWNLOAD ROUTES";
const end = "# END OC GENERATED DOWNLOAD ROUTES";
const files = [
  "operations/contextoctopus.unified.nginx.conf",
  "operations/contextoctopus.fallback.nginx.conf",
];

export function renderDownloadRoutes(release) {
  validateReleaseDescriptor(release);
  // An artifact descriptor can remain visible while a release is held back,
  // but an unavailable artifact must never acquire an Nginx byte route. This
  // keeps the public edge fail-closed even if old files still exist on disk.
  const locations = release.artifacts.filter((artifact) => artifact.available).map((artifact) => {
    const url = `/downloads/oc/${release.version}/${artifact.filename}`;
    return `location = ${url} {
    auth_request off;
    alias /var/www/contextoctopus/current${url};
    types { }
    default_type ${artifact.contentType};
    gzip off;
    max_ranges 1;
    add_header Content-Disposition 'attachment; filename="${artifact.filename}"';
    add_header Cache-Control "public, max-age=31536000, immutable";
    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options "nosniff" always;
    limit_except GET { deny all; }
}`;
  });
  if (release.channel === "stable") {
    for (const artifact of release.artifacts.filter((artifact) => artifact.available && artifact.signing !== "unsigned"
      && (artifact.platform !== "macos" || artifact.filename.endsWith(".zip")))) {
      const url = updateMetadataPath(artifact);
      locations.push(`location = ${url} {
    auth_request off;
    alias /var/www/contextoctopus/current${url};
    types { }
    default_type application/yaml;
    add_header Cache-Control "no-store";
    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options "nosniff" always;
    limit_except GET { deny all; }
}`);
    }
  }
  return `${begin}\n${locations.join("\n\n")}\n${end}`;
}

export function replaceDownloadRoutes(source, rendered) {
  const newline = source.includes("\r\n") ? "\r\n" : "\n";
  rendered = rendered.replace(/\r?\n/g, newline);
  const start = source.indexOf(begin);
  const finish = source.indexOf(end);
  assert(start >= 0 && finish > start, "Nginx config is missing the generated download-route markers.");
  assert.equal(source.indexOf(begin, start + begin.length), -1, "Nginx config has duplicate generated-route start markers.");
  assert.equal(source.indexOf(end, finish + end.length), -1, "Nginx config has duplicate generated-route end markers.");
  return source.slice(0, start) + rendered + source.slice(finish + end.length);
}

export async function syncDownloadRoutes({ write = false } = {}) {
  const release = JSON.parse(await readFile(resolve(root, "downloads/release.json"), "utf8"));
  const rendered = renderDownloadRoutes(release);
  const stale = [];
  for (const relative of files) {
    const path = resolve(root, relative);
    const source = await readFile(path, "utf8");
    const expected = replaceDownloadRoutes(source, rendered);
    if (expected === source) continue;
    stale.push(relative);
    if (write) await writeFile(path, expected);
  }
  if (stale.length && !write) {
    throw new Error(`Generated native download routes are stale: ${stale.join(", ")}. Run npm run sync:download-routes.`);
  }
  return stale;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const mode = process.argv[2] ?? "--check";
  if (!["--check", "--write"].includes(mode) || process.argv.length > 3) {
    console.error("Usage: node scripts/sync-download-edge.mjs [--check|--write]");
    process.exitCode = 2;
  } else {
    syncDownloadRoutes({ write: mode === "--write" }).then((stale) => {
      console.log(mode === "--write" && stale.length
        ? `Updated exact native download routes in ${stale.length} edge configs.`
        : "Exact native download routes match the release descriptor.");
    }).catch((error) => {
      console.error(error.message);
      process.exitCode = 1;
    });
  }
}
