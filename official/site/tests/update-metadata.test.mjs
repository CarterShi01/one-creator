import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createServer } from "node:http";
import { once } from "node:events";
import { createRequire } from "node:module";
import test from "node:test";
import { buildUpdateMetadata, updateMetadataPath } from "../scripts/update-metadata.mjs";
import { downloadMiddleware } from "../scripts/desktop-downloads.mjs";
import { renderDownloadRoutes, replaceDownloadRoutes } from "../scripts/sync-download-edge.mjs";

const requireHost = createRequire(new URL("../../../frontend/client/host/package.json", import.meta.url));
const { load } = requireHost("js-yaml");
const { validateUpdate, APPROVED_ORIGIN } = requireHost("./lib/updater.cjs");
const bytes = Buffer.from("metadata mechanical fixture, not a signed installer");
const artifact = { platform: "windows", arch: "x64", filename: "OC-0.4.2-win-x64.exe",
  contentType: "application/vnd.microsoft.portable-executable", signing: "authenticode", available: true,
  size: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex") };
const catalog = { schemaVersion: 2, product: "OC", scope: "windows-first", channel: "stable", label: "CURRENT RELEASE",
  version: "0.4.2", releaseNotes: ["Metadata fixture only"], artifacts: [artifact] };
const files = new Map([[`/downloads/oc/0.4.2/${artifact.filename}`, {
  artifact, stat: { size: artifact.size }, sha512: createHash("sha512").update(bytes).digest("base64"),
}]]);

test("only an available stable signed descriptor acquires standard updater metadata consumed by the native validator", () => {
  const metadata = buildUpdateMetadata(catalog, files);
  const path = updateMetadataPath(artifact);
  assert.equal(path, "/downloads/updates/win32-x64/latest.yml");
  const info = load(metadata.get(path));
  assert.equal(validateUpdate(info, APPROVED_ORIGIN, "win32", "x64"), catalog.version);
  assert.equal(info.files[0].sha512, createHash("sha512").update(bytes).digest("base64"));
  for (const channel of ["dev-preview", "release-candidate"]) assert.equal(buildUpdateMetadata({ ...catalog, channel }, files).size, 0);
  assert.equal(buildUpdateMetadata({ ...catalog, artifacts: [{ ...artifact, available: false }] }, files).size, 0);
  assert.throws(() => buildUpdateMetadata(catalog, new Map()), /exact verified/);
});

test("updater routes are exact mutable metadata paths, never a download namespace fallback", async () => {
  const updates = buildUpdateMetadata(catalog, files);
  const routes = renderDownloadRoutes(catalog);
  assert.match(routes, /location = \/downloads\/updates\/win32-x64\/latest\.yml/);
  assert.match(routes, /Cache-Control "no-store"/);
  const middleware = downloadMiddleware({ catalog, files: new Map(), updates });
  const server = createServer((request, response) => middleware(request, response, () => { response.writeHead(404); response.end(); }));
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  try {
    const origin = `http://127.0.0.1:${server.address().port}`;
    const path = updateMetadataPath(artifact), response = await fetch(origin + path);
    assert.equal(response.status, 200);
    assert.match(response.headers.get("content-type"), /application\/yaml/);
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.equal(validateUpdate(load(await response.text()), APPROVED_ORIGIN, "win32", "x64"), "0.4.2");
    assert.equal((await fetch(origin + path, { method: "HEAD" })).headers.get("content-length"), String(Buffer.byteLength(updates.get(path))));
    assert.equal((await fetch(origin + path, { method: "POST" })).status, 405);
    assert.equal((await fetch(origin + path.replace("latest", "%6catest"))).status, 404);
    assert.equal((await fetch(origin + "/downloads/updates/unknown/latest.yml")).status, 404);
  } finally { await new Promise((resolve) => server.close(resolve)); }
});

test("generated update routes preserve the source checkout line endings", () => {
  const source = "# header\r\n# BEGIN OC GENERATED DOWNLOAD ROUTES\r\n\r\n# END OC GENERATED DOWNLOAD ROUTES\r\n# footer\r\n";
  const rendered = "# BEGIN OC GENERATED DOWNLOAD ROUTES\n\n# END OC GENERATED DOWNLOAD ROUTES";
  assert.equal(replaceDownloadRoutes(source, rendered), source);
});
