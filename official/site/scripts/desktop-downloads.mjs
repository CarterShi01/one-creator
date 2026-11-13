import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { copyFile, lstat, mkdir, open, readFile, realpath, rename, rm } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { pipeline } from "node:stream/promises";
import { bi } from "../src/bilingual.js";
import { renderDownloads } from "../src/download-view.js";
import { releasePresentation, validateReleaseDescriptor } from "../src/release-contract.js";
import { buildUpdateMetadata } from "./update-metadata.mjs";

const websiteRoot = fileURLToPath(new URL("../", import.meta.url));
export const release = JSON.parse(await readFile(new URL("../downloads/release.json", import.meta.url), "utf8"));
const nativePrefix = `/downloads/oc/${release.version}/`;
validateReleaseDescriptor(release);

// The page templates carry no release wording of their own: the channel decides
// what a visitor is told, and an unresolved placeholder fails the build.
export function transformReleaseHtml(html, descriptor = release) {
  const presentation = releasePresentation(descriptor);
  const question = presentation.question
    ? `<details class="faq-item" data-release-question><summary>${bi(presentation.question.q.en, presentation.question.q.zh)}</summary><p>${bi(presentation.question.a.en, presentation.question.a.zh)}</p></details>`
    : "";
  const replacements = {
    "%OC_DESKTOP_VERSION%": descriptor.version,
    "%OC_RELEASE_BADGE%": bi(presentation.badge.en, presentation.badge.zh),
    "%OC_RELEASE_QUESTION%": question,
  };
  let output = html;
  for (const [token, value] of Object.entries(replacements)) output = output.replaceAll(token, value);
  if (/%OC_(?:DESKTOP|RELEASE)_[A-Z_]+%/.test(output)) throw new Error("Website release-state placeholder was not resolved");
  return output;
}

async function verifyFile(directory, artifact) {
  const path = join(directory, artifact.filename);
  const stat = await lstat(path);
  if (!stat.isFile() || stat.isSymbolicLink() || stat.size !== artifact.size) throw new Error("Invalid native file");
  const actual = await realpath(path);
  if (dirname(actual) !== await realpath(directory)) throw new Error("Native file escaped publication directory");
  const hash = createHash("sha256");
  const updaterHash = createHash("sha512");
  for await (const chunk of createReadStream(actual)) { hash.update(chunk); updaterHash.update(chunk); }
  if (hash.digest("hex") !== artifact.sha256) throw new Error("Native checksum mismatch");
  const after = await lstat(actual);
  if (after.size !== stat.size || after.mtimeMs !== stat.mtimeMs || after.ino !== stat.ino) {
    throw new Error("Native file changed during verification");
  }
  return { path: actual, stat: after, artifact, sha512: updaterHash.digest("base64") };
}

export async function loadPublication({ artifactDirectory = resolve(websiteRoot, "..", "..", "frontend", "client", "host", "dist"), required = false } = {}) {
  const files = new Map();
  const artifacts = await Promise.all(release.artifacts.map(async (artifact) => {
    try {
      const verified = await verifyFile(artifactDirectory, artifact);
      files.set(`${nativePrefix}${artifact.filename}`, verified);
      return { ...artifact, available: true, url: `${nativePrefix}${artifact.filename}` };
    } catch (error) {
      return { ...artifact, available: false, url: null,
        unavailableReason: error.code === "ENOENT" ? "artifact-missing" : "artifact-invalid" };
    }
  }));
  if (required && artifacts.some((artifact) => !artifact.available)) {
    throw new Error(`Required OC download publication failed: ${artifacts.filter((artifact) => !artifact.available).map((artifact) => `${artifact.filename} (${artifact.unavailableReason})`).join(", ")}`);
  }
  const catalog = { ...release, artifacts };
  return { catalog, files, updates: buildUpdateMetadata(catalog, files) };
}

function jsonResponse(response, status, value) {
  const body = JSON.stringify(value);
  response.writeHead(status, { "Content-Type": "application/json; charset=utf-8",
    "Content-Length": Buffer.byteLength(body), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" });
  response.end(body);
}

export function downloadMiddleware(publication) {
  const catalogBody = JSON.stringify(publication.catalog, null, 2) + "\n";
  return async (request, response, next) => {
    const pathname = (request.url || "").split("?")[0];
    let decoded;
    try { decoded = decodeURIComponent(pathname); } catch { decoded = pathname; }
    if (!decoded.startsWith("/downloads/") && decoded !== "/downloads") return next();
    if (!["GET", "HEAD"].includes(request.method)) {
      response.setHeader("Allow", "GET, HEAD");
      return jsonResponse(response, 405, { error: "method-not-allowed" });
    }
    if (pathname === "/downloads/catalog.json") {
      response.writeHead(200, { "Content-Type": "application/json; charset=utf-8",
        "Content-Length": Buffer.byteLength(catalogBody), "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff" });
      return response.end(request.method === "HEAD" ? undefined : catalogBody);
    }
    const update = publication.updates?.get(pathname);
    if (update !== undefined) {
      response.writeHead(200, { "Content-Type": "application/yaml; charset=utf-8", "Content-Length": Buffer.byteLength(update),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" });
      return response.end(request.method === "HEAD" ? undefined : update);
    }
    const file = publication.files.get(pathname);
    if (!file) return jsonResponse(response, 404, { error: "download-unavailable" });
    let handle;
    try {
      const current = await lstat(file.path);
      handle = await open(file.path, "r");
      const stat = await handle.stat();
      if (!current.isFile() || current.isSymbolicLink() || stat.size !== file.stat.size ||
          stat.mtimeMs !== file.stat.mtimeMs || stat.ino !== file.stat.ino) {
        await handle.close();
        return jsonResponse(response, 503, { error: "download-changed" });
      }
      const etag = `"${file.artifact.sha256}"`;
      const headers = { "Content-Type": file.artifact.contentType, "Accept-Ranges": "bytes",
        "Content-Disposition": `attachment; filename="${file.artifact.filename}"`,
        "Cache-Control": "public, max-age=31536000, immutable", "ETag": etag,
        "Last-Modified": stat.mtime.toUTCString(), "X-Content-Type-Options": "nosniff" };
      if (request.headers["if-none-match"]?.split(",").map((value) => value.trim()).includes(etag)) {
        await handle.close();
        response.writeHead(304, headers);
        return response.end();
      }
      let start = 0;
      let end = stat.size - 1;
      let status = 200;
      const range = request.headers.range;
      const ifRange = request.headers["if-range"];
      if (range && (!ifRange || ifRange === etag || ifRange === headers["Last-Modified"])) {
        const match = /^bytes=(\d*)-(\d*)$/.exec(range);
        if (match && (match[1] || match[2])) {
          if (!match[1]) start = Math.max(0, stat.size - Number(match[2]));
          else start = Number(match[1]);
          end = match[1] && match[2] ? Math.min(Number(match[2]), end) : end;
        }
        if (!match || (!match[1] && !match[2]) || !Number.isSafeInteger(start) ||
            !Number.isSafeInteger(end) || start > end || start >= stat.size ||
            (!match[1] && Number(match[2]) === 0)) {
          await handle.close();
          response.writeHead(416, { ...headers, "Content-Range": `bytes */${stat.size}`, "Content-Length": "0" });
          return response.end();
        }
        status = 206;
        headers["Content-Range"] = `bytes ${start}-${end}/${stat.size}`;
      }
      headers["Content-Length"] = String(end - start + 1);
      response.writeHead(status, headers);
      if (request.method === "HEAD") {
        await handle.close();
        return response.end();
      }
      await pipeline(handle.createReadStream({ start, end, autoClose: true }), response);
    } catch {
      await handle?.close().catch(() => {});
      if (!response.headersSent) jsonResponse(response, 503, { error: "download-unavailable" });
      else response.destroy();
    }
  };
}

export function desktopDownloads({ artifactDirectory, required = false } = {}) {
  let publication;
  let outputDirectory;
  const getPublication = () => publication ??= loadPublication({ artifactDirectory, required });
  return {
    name: "oc-verified-desktop-downloads",
    configResolved(config) { outputDirectory = resolve(config.root, config.build.outDir); },
    async configureServer(server) {
      const downloads = downloadMiddleware(await getPublication());
      // In development the page script imports the descriptor as a module from the same folder name.
      server.middlewares.use((request, response, next) =>
        (request.url || "").startsWith("/downloads/release.json?") ? next() : downloads(request, response, next));
    },
    async configurePreviewServer(server) {
      const built = await loadPublication({ artifactDirectory: join(outputDirectory, "downloads", "oc", release.version), required });
      const stored = JSON.parse(await readFile(join(outputDirectory, "downloads", "catalog.json"), "utf8"));
      // Preview must describe the built release, not opportunistically expose source files.
      const expected = { ...release, artifacts: release.artifacts.map((artifact, index) => {
        const published = stored.artifacts?.[index];
        if (typeof published?.available !== "boolean" ||
            published.available !== built.catalog.artifacts[index].available ||
            (!published.available && !["artifact-missing", "artifact-invalid"].includes(published.unavailableReason))) {
          throw new Error("Built download catalog does not match verified staged files");
        }
        return { ...artifact, available: published.available,
          url: published.available ? `${nativePrefix}${artifact.filename}` : null,
          ...(!published.available ? { unavailableReason: published.unavailableReason } : {}) };
      }) };
      if (JSON.stringify(stored) !== JSON.stringify(expected)) throw new Error("Built download metadata does not match release descriptor");
      for (const [url, source] of built.updates) {
        if (await readFile(join(outputDirectory, ...url.slice(1).split("/")), "utf8") !== source) throw new Error("Built updater metadata changed");
      }
      server.middlewares.use(downloadMiddleware({ catalog: stored, files: built.files, updates: built.updates }));
    },
    async transformIndexHtml(html) {
      const versioned = transformReleaseHtml(html);
      if (!versioned.includes("<!-- OC_DOWNLOADS -->")) return versioned;
      return versioned.replace("<!-- OC_DOWNLOADS -->", renderDownloads((await getPublication()).catalog));
    },
    async generateBundle() {
      const current = await getPublication();
      this.emitFile({ type: "asset", fileName: "downloads/catalog.json",
        source: JSON.stringify(current.catalog, null, 2) + "\n" });
      for (const [url, source] of current.updates) this.emitFile({ type: "asset", fileName: url.slice(1), source });
      this.emitFile({ type: "asset", fileName: "downloads/release.json",
        source: await readFile(new URL("../downloads/release.json", import.meta.url)) });
      this.emitFile({ type: "asset", fileName: "downloads/release.json.sig",
        source: await readFile(new URL("../downloads/release.json.sig", import.meta.url)) });
    },
    async closeBundle() {
      if (!publication) return;
      for (const [url, file] of (await publication).files) {
        const destination = join(outputDirectory, ...url.slice(1).split("/"));
        const staging = `${destination}.partial`;
        await mkdir(dirname(destination), { recursive: true });
        try {
          await copyFile(file.path, staging);
          await verifyFile(dirname(staging), { ...file.artifact, filename: `${file.artifact.filename}.partial` });
          await rename(staging, destination);
        } finally {
          await rm(staging, { force: true });
        }
      }
    },
  };
}
