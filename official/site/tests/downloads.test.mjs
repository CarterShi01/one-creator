import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createServer } from "node:http";
import { mkdir, open, readFile, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { once } from "node:events";
import { test } from "node:test";
import { desktopDownloads, downloadMiddleware, loadPublication, release } from "../scripts/desktop-downloads.mjs";

async function serve(publication, run) {
  const middleware = downloadMiddleware(publication);
  const server = createServer((request, response) => middleware(request, response, () => {
    response.writeHead(404);
    response.end("not found");
  }));
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  try { await run(`http://127.0.0.1:${server.address().port}`); }
  finally { await new Promise((resolve) => server.close(resolve)); }
}

test("source-only CI: missing and corrupt files fail closed and required publication rejects", async () => {
  const directory = resolve("website-download-test-" + process.pid);
  await mkdir(directory, { recursive: true });
  try {
    const unavailable = await loadPublication({ artifactDirectory: directory });
    assert.equal(unavailable.files.size, 0);
    for (const artifact of unavailable.catalog.artifacts) {
      assert.equal(artifact.available, false);
      assert.equal(artifact.url, null);
      assert.equal(artifact.unavailableReason, "artifact-missing");
    }
    await assert.rejects(loadPublication({ artifactDirectory: directory, required: true }), /Required OC download publication failed/);
    await writeFile(resolve(directory, release.artifacts[0].filename), "not an installer");
    const corrupt = await loadPublication({ artifactDirectory: directory });
    assert.equal(corrupt.catalog.artifacts[0].unavailableReason, "artifact-invalid");
    const sameSize = await open(resolve(directory, release.artifacts[0].filename), "r+");
    await sameSize.truncate(release.artifacts[0].size);
    await sameSize.close();
    const wrongDigest = await loadPublication({ artifactDirectory: directory });
    assert.equal(wrongDigest.catalog.artifacts[0].available, false);
    assert.equal(wrongDigest.catalog.artifacts[0].unavailableReason, "artifact-invalid");
    await assert.rejects(loadPublication({ artifactDirectory: directory, required: true }), /Required OC download publication failed/);
    await serve(corrupt, async (origin) => {
      const response = await fetch(origin + "/downloads/catalog.json");
      assert.equal(response.status, 200);
      assert.equal(response.headers.get("cache-control"), "no-store");
      assert.deepEqual(await response.json(), corrupt.catalog);
      for (const path of [`/downloads/oc/${release.version}/` + release.artifacts[0].filename,
        "/downloads/unknown.exe", "/downloads/%2e%2e/package.json", "/downloads%2fsecret",
        `/downloads/oc/${release.version}/%4fC-${release.version}-win-x64.exe`]) {
        const unavailable = await fetch(origin + path);
        assert.equal(unavailable.status, 404, path);
        assert.doesNotMatch(unavailable.headers.get("content-type") || "", /html/);
      }
      assert.equal((await fetch(origin + "/downloads/catalog.json", { method: "POST" })).status, 405);
      const head = await fetch(origin + "/downloads/catalog.json", { method: "HEAD" });
      assert.equal(head.status, 200);
      assert.equal((await head.arrayBuffer()).byteLength, 0);
    });
    const plugin = desktopDownloads({ artifactDirectory: directory });
    plugin.configResolved({ root: directory, build: { outDir: "dist" } });
    let catalog;
    await plugin.generateBundle.call({ emitFile(output) {
      if (output.fileName === "downloads/catalog.json") catalog = JSON.parse(output.source);
    } });
    assert.equal(catalog.artifacts[0].available, false);
    const html = await plugin.transformIndexHtml("<!-- OC_DOWNLOADS -->");
    assert.doesNotMatch(html, /href=/);
    await plugin.closeBundle();
  } finally { await rm(directory, { recursive: true, force: true }); }
});

test("real supplied artifacts: full HTTP bytes, digest, ranges and immutable headers", async (context) => {
  const publication = await loadPublication();
  if (publication.files.size !== release.artifacts.length) {
    context.skip("Native artifacts not present: unavailable/publication tests still ran");
    return;
  }
  await serve(publication, async (origin) => {
    for (const artifact of publication.catalog.artifacts) {
      const response = await fetch(origin + artifact.url);
      assert.equal(response.status, 200);
      assert.equal(response.headers.get("content-length"), String(artifact.size));
      assert.equal(response.headers.get("content-type"), artifact.contentType);
      assert.equal(response.headers.get("accept-ranges"), "bytes");
      assert.equal(response.headers.get("cache-control"), "public, max-age=31536000, immutable");
      assert.equal(response.headers.get("content-disposition"), `attachment; filename="${artifact.filename}"`);
      assert.equal(response.headers.get("x-content-type-options"), "nosniff");
      const hash = createHash("sha256");
      let size = 0;
      for await (const chunk of response.body) { hash.update(chunk); size += chunk.length; }
      assert.equal(size, artifact.size);
      assert.equal(hash.digest("hex"), artifact.sha256);
      const range = await fetch(origin + artifact.url, { headers: { Range: "bytes=0-31" } });
      assert.equal(range.status, 206);
      assert.equal(range.headers.get("content-range"), `bytes 0-31/${artifact.size}`);
      const bytes = Buffer.from(await range.arrayBuffer());
      assert.equal(bytes.length, 32);
      if (artifact.platform === "windows") assert.equal(bytes.subarray(0, 2).toString(), "MZ");
      const tail = await fetch(origin + artifact.url, { headers: { Range: "bytes=-12" } });
      assert.equal(tail.status, 206);
      assert.equal((await tail.arrayBuffer()).byteLength, 12);
      const head = await fetch(origin + artifact.url, { method: "HEAD" });
      assert.equal(head.status, 200);
      assert.equal(head.headers.get("content-length"), String(artifact.size));
      for (const invalid of ["bytes=9999999999-", "bytes=50-10", "bytes=-0", "bytes=0-1,4-5", "bad"]) {
        const response = await fetch(origin + artifact.url, { headers: { Range: invalid } });
        assert.equal(response.status, 416, invalid);
        assert.equal(response.headers.get("content-range"), `bytes */${artifact.size}`);
      }
      assert.equal((await fetch(origin + artifact.url, { headers: { "If-None-Match": `"${artifact.sha256}"` } })).status, 304);
    }
  });
});

test("release descriptor and client expose the same pinned metadata", async () => {
  const descriptor = JSON.parse(await readFile(new URL("../downloads/release.json", import.meta.url), "utf8"));
  assert.deepEqual(descriptor, release);
  const total = release.artifacts.reduce((sum, item) => sum + item.size, 0);
  assert(total > 0);
  if (release.channel === "dev-preview" && release.version === "0.2.1") assert.equal(total, 123317233);
  assert.equal(release.scope, "windows-first");
  assert.deepEqual(release.artifacts.map(({ platform, arch }) => `${platform}:${arch}`), ["windows:x64"]);
});

test("release version is resolved in every HTML entry", async () => {
  const plugin = desktopDownloads();
  const html = await plugin.transformIndexHtml("<p>v%OC_DESKTOP_VERSION%</p>");
  assert.equal(html, `<p>v${release.version}</p>`);
});
