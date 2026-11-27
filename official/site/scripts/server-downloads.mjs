import { createHash } from "node:crypto";
import { lstat, readFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { renderServerInstall, validateServerCatalog } from "../src/server-install.js";

const unavailable = {
  schema: "oc.server-acquisition/2", status: "unavailable",
  reason: "The Linux server installer is completing public release checks. Installation is not yet available.",
  version: null, release_id: null, official_origin: "https://oc.enjoyapier.cloud", command: null,
  manifest: null, signature: null, runtime: null, bootstrap: null,
};
const unavailableScript = "#!/usr/bin/env bash\nprintf '%s\\n' 'OC Linux center installation is not published. No changes were made.' >&2\nexit 1\n";

async function readRegular(path, maximum) {
  const before = await lstat(path);
  if (!before.isFile() || before.isSymbolicLink() || before.nlink !== 1 || before.size > maximum) {
    throw new Error("Linux website input must be one bounded regular file");
  }
  const bytes = await readFile(path);
  const after = await lstat(path);
  if (bytes.length !== before.size || after.size !== before.size || after.mtimeMs !== before.mtimeMs ||
      after.ino !== before.ino) throw new Error("Linux website input changed while reading");
  return bytes;
}

export async function loadServerEntry(directory) {
  if (!directory) return { catalog: unavailable, script: unavailableScript };
  const directoryStat = await lstat(directory);
  if (!directoryStat.isDirectory() || directoryStat.isSymbolicLink()) {
    throw new Error("Linux website input must be a real publication directory");
  }
  const catalog = validateServerCatalog(JSON.parse(await readRegular(join(directory, "catalog.json"), 64 * 1024)));
  if (catalog.status !== "available") throw new Error("Configured Linux publication must pass every availability gate");
  const script = await readRegular(join(directory, "install.sh"), 64 * 1024);
  if (script.length !== catalog.bootstrap.size ||
      createHash("sha256").update(script).digest("hex") !== catalog.bootstrap.sha256) {
    throw new Error("Linux bootstrap bytes differ from the approved catalog");
  }
  // verification.json is the anonymous public re-download proof written by
  // deployment/release_host.py verify-publication.
  const proof = JSON.parse(await readRegular(join(directory, "verification.json"), 128 * 1024));
  const files = proof.artifacts;
  const expected = [
    { url: catalog.manifest.url, sha256: catalog.manifest.sha256 },
    ...Object.values(catalog.runtime).map((artifact) => ({ url: artifact.url, sha256: artifact.sha256 })),
  ];
  if (proof.ok !== true || proof.version !== catalog.version || proof.release_id !== catalog.release_id ||
      proof.artifact_count !== 4 || !Array.isArray(files) || files.length !== 4 ||
      !files.some((file) => file.url === catalog.signature.url && /^[a-f0-9]{64}$/.test(file.sha256) &&
        typeof file.sha256 === "string" && file.redirected === false && file.immutable_cache === true) ||
      expected.some((artifact) => !files.some((file) => file.url === artifact.url &&
        file.sha256 === artifact.sha256 && file.redirected === false && file.immutable_cache === true))) {
    throw new Error("Linux website publication is missing its bound public-file evidence");
  }
  return { catalog, script };
}

export function serverDownloads({ directory } = {}) {
  let entry;
  let output;
  const load = () => entry ??= loadServerEntry(directory);
  function middleware(publication) {
    return (request, response, next) => {
      const path = (request.url || "").split("?")[0];
      if (path !== "/install.sh" && !path.startsWith("/server/") && path !== "/server") return next();
      if (!["GET", "HEAD"].includes(request.method)) {
        response.writeHead(405, { Allow: "GET, HEAD", "Content-Type": "application/json", "Cache-Control": "no-store",
          "X-Content-Type-Options": "nosniff" });
        return response.end('{"error":"method-not-allowed"}');
      }
      if (!["/install.sh", "/server/catalog.json"].includes(path)) {
        response.writeHead(404, { "Content-Type": "application/json", "Cache-Control": "no-store",
          "X-Content-Type-Options": "nosniff" });
        return response.end('{"error":"server-download-unavailable"}');
      }
      const body = path === "/install.sh" ? publication.script : JSON.stringify(publication.catalog);
      response.writeHead(200, {
        "Content-Type": path === "/install.sh" ? "text/x-shellscript; charset=utf-8" : "application/json; charset=utf-8",
        "Content-Length": Buffer.byteLength(body), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
      });
      response.end(request.method === "HEAD" ? undefined : body);
    };
  }
  return {
    name: "oc-verified-linux-server-entry",
    configResolved(config) { output = resolve(config.root, config.build.outDir); },
    async configureServer(server) { server.middlewares.use(middleware(await load())); },
    async configurePreviewServer(server) {
      const catalog = validateServerCatalog(JSON.parse(await readFile(join(output, "server", "catalog.json"), "utf8")));
      const script = await readFile(join(output, "install.sh"), "utf8");
      const expected = await load();
      if (JSON.stringify(catalog) !== JSON.stringify(expected.catalog) || script !== expected.script.toString()) {
        throw new Error("Built Linux acquisition differs from the verified website input");
      }
      server.middlewares.use(middleware({ catalog, script }));
    },
    async transformIndexHtml(html) {
      return html.includes("<!-- OC_SERVER_INSTALL -->")
        ? html.replace("<!-- OC_SERVER_INSTALL -->", renderServerInstall((await load()).catalog)) : html;
    },
    async generateBundle() {
      const publication = await load();
      this.emitFile({ type: "asset", fileName: "install.sh", source: publication.script });
      this.emitFile({ type: "asset", fileName: "server/catalog.json", source: JSON.stringify(publication.catalog, null, 2) + "\n" });
    },
  };
}
