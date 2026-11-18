import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

// A broken proxy route must fail the edge acceptance instead of holding the
// release process and its disposable container open indefinitely.  Keep the
// timeout local to this test; production acquisition has its own larger bounds.
const nativeFetch = globalThis.fetch;
const fetch = (input, init = {}) => nativeFetch(input, {
  ...init,
  signal: init.signal ?? AbortSignal.timeout(10_000),
});

// Opt-in local integration check. Uses an existing image only; never pulls or deploys.
const root = fileURLToPath(new URL("../", import.meta.url));
const scratch = resolve(root, `.test-output-nginx-${process.pid}`);
const name = `oc-website-edge-test-${process.pid}`;
const docker = (args) => {
  const result = spawnSync("docker", args, { encoding: "utf8", windowsHide: true });
  if (result.status !== 0) throw new Error(result.stderr || "Docker command failed");
  return result.stdout.trim();
};
const image = process.env.OC_WEBSITE_NGINX_IMAGE ||
  docker(["image", "ls", "--quiet", "nginxinc/nginx-unprivileged"]).split(/\r?\n/)[0];
if (!image) throw new Error("No local nginx image. Set OC_WEBSITE_NGINX_IMAGE to an already installed image.");
docker(["image", "inspect", image]);
const catalog = JSON.parse(await readFile(resolve(root, "dist", "downloads", "catalog.json"), "utf8"));
let processHandle;
let output = "";
try {
  await mkdir(resolve(scratch, "app"), { recursive: true });
  await mkdir(resolve(scratch, "desktop", "assets"), { recursive: true });
  await mkdir(resolve(scratch, "autopilot"), { recursive: true });
  await writeFile(resolve(scratch, "app", "index.html"), '<meta name="oc-build-revision" content="route-fixture"><h1>Application route fixture</h1>');
  await writeFile(resolve(scratch, "desktop", "index.html"), '<meta name="oc-frontend-surface" content="desktop"><h1>Independent client route fixture</h1>');
  await writeFile(resolve(scratch, "desktop", "assets", "client.js"), 'export const client = "independent";');
  await writeFile(resolve(scratch, "autopilot", "install.sh"), "#!/usr/bin/env bash\nexit 0\n");
  await writeFile(resolve(scratch, "autopilot", "release.json"), JSON.stringify({
    schema: "oc.autopilot-native-publication/2",
    version: "0.1.0",
    artifacts: {
      "linux-x86_64": {
        file: "oc-autopilot-0.1.0-linux-x86_64.tar.xz",
        protection: { proprietary_native: true },
      },
    },
  }) + "\n");
  await writeFile(resolve(scratch, "autopilot", "release.json.sig"), Buffer.alloc(64, 1));
  await writeFile(resolve(scratch, "autopilot", "oc-autopilot-0.1.0-linux-x86_64.tar.xz"), Buffer.alloc(128, 2));
  await writeFile(resolve(scratch, "oc-device-setup.conf"), "# Not exercised by this public-edge route check.\n");
  const appSource = await readFile(resolve(root, "operations", "oc-cockpit-next-app.conf"), "utf8");
  await writeFile(resolve(scratch, "oc-cockpit-next-app.conf"), appSource
    .replace("/var/log/nginx/oc-cockpit-next.access.log", "/workspace/oc-cockpit-next.access.log")
    .replace("/var/log/nginx/oc-cockpit-next.error.log", "/workspace/oc-cockpit-next.error.log"));
  const unifiedSource = await readFile(resolve(root, "operations", "contextoctopus.unified.nginx.conf"), "utf8");
  await writeFile(resolve(scratch, "contextoctopus-unified.conf"), unifiedSource.replace(
    "proxy_set_header X-Real-IP $remote_addr;\n}",
    "proxy_set_header X-Real-IP $remote_addr;\n    proxy_set_header X-Preview-Test $http_x_oc_preview_test;\n}",
  ));
  await writeFile(resolve(scratch, "nginx.conf"), `
pid /workspace/nginx.pid;
error_log stderr;
events { }
http {
    include /etc/nginx/mime.types;
    include /etc/nginx/snippets/oc-cockpit-desktop-map.conf;
    client_body_temp_path /workspace/client_body;
    proxy_temp_path /workspace/proxy;
    fastcgi_temp_path /workspace/fastcgi;
    uwsgi_temp_path /workspace/uwsgi;
    scgi_temp_path /workspace/scgi;
    server {
        listen 8080;
        include /etc/nginx/snippets/oc-cockpit-next-app.conf;
        include /etc/nginx/snippets/contextoctopus-unified.conf;
    }
    server {
        listen 8081;
        include /etc/nginx/snippets/oc-cockpit-next-app.conf;
        include /etc/nginx/snippets/contextoctopus-fallback.conf;
    }
    server {
        listen 8082;
        include /etc/nginx/snippets/contextoctopus-staging.conf;
    }
    # Loopback stand-in for the official identity service. Normal route tests
    # are admitted; one explicit header exercises the unauthenticated gate.
    server {
        listen 18787;
        location = /api/preview/session {
            if ($http_x_preview_test = deny) { return 401; }
            return 204;
        }
        location / { return 502; }
    }
}
`);
  const mount = (source, target, readonly = true) => ["--mount", `type=bind,source=${source},target=${target}${readonly ? ",readonly" : ""}`];
  // Run the disposable edge with the invoking user's identity.  Nginx writes
  // its temporary directories below the bind-mounted scratch root; using
  // root here leaves those directories undeletable by the test runner and can
  // keep the cleanup path waiting after every otherwise-successful check.
  const args = ["run", "--rm", "--name", name, "--user", `${process.getuid()}:${process.getgid()}`,
    "--publish", "127.0.0.1::8080", "--publish", "127.0.0.1::8081", "--publish", "127.0.0.1::8082",
    ...mount(scratch, "/workspace", false),
    ...mount(resolve(scratch, "app"), "/var/www/oc-cockpit-next/current"),
    ...mount(resolve(scratch, "desktop"), "/var/www/oc-cockpit-desktop/current"),
    ...mount(resolve(scratch, "autopilot"), "/var/www/contextoctopus-autopilot/current"),
    ...mount(resolve(root, "dist"), "/var/www/contextoctopus/current"),
    ...mount(resolve(root, "dist"), "/var/www/contextoctopus-staging/current"),
    ...mount(resolve(scratch, "oc-cockpit-next-app.conf"), "/etc/nginx/snippets/oc-cockpit-next-app.conf"),
    ...mount(resolve(root, "operations", "oc-cockpit-desktop-map.conf"), "/etc/nginx/snippets/oc-cockpit-desktop-map.conf"),
    ...mount(resolve(scratch, "oc-device-setup.conf"), "/etc/nginx/snippets/oc-device-setup.conf"),
    ...mount(resolve(scratch, "contextoctopus-unified.conf"), "/etc/nginx/snippets/contextoctopus-unified.conf"),
    ...mount(resolve(root, "operations", "contextoctopus.fallback.nginx.conf"), "/etc/nginx/snippets/contextoctopus-fallback.conf"),
    ...mount(resolve(root, "operations", "contextoctopus.staging.nginx.conf"), "/etc/nginx/snippets/contextoctopus-staging.conf"),
    "--entrypoint", "nginx", image, "-c", "/workspace/nginx.conf", "-g", "daemon off;"];
  processHandle = spawn("docker", args, { windowsHide: true });
  processHandle.stdout.on("data", (chunk) => { output += chunk; });
  processHandle.stderr.on("data", (chunk) => { output += chunk; });
  let origins;
  let stagingOrigin;
  for (let attempt = 0; attempt < 50; attempt += 1) {
    if (processHandle.exitCode !== null) throw new Error(output);
    const ports = ["8080/tcp", "8081/tcp", "8082/tcp"].map((port) =>
      spawnSync("docker", ["port", name, port], { encoding: "utf8", windowsHide: true }));
    if (ports.every((port) => port.status === 0 && port.stdout.trim())) {
      const addresses = ports.map((port) => port.stdout.trim());
      origins = addresses.slice(0, 2).map((address) => `http://${address}`);
      stagingOrigin = `http://${addresses[2]}`;
      try { await fetch(origins[0] + "/downloads/catalog.json"); break; } catch { origins = undefined; }
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  assert(origins, `Nginx did not become ready: ${output}`);
  const gated = await fetch(origins[0] + "/", { headers: { "x-oc-preview-test": "deny" } });
  assert.equal(gated.status, 200);
  assert.match(gated.headers.get("x-robots-tag"), /noindex/);
  assert.match(await gated.text(), /OC \/ private preview/);
  assert.equal((await fetch(origins[0] + "/preview-access.js")).status, 200);
  assert(stagingOrigin, `Staging Nginx did not become ready: ${output}`);
  for (const origin of origins) {
    const serverResponse = await fetch(origin + "/server/catalog.json");
    assert.equal(serverResponse.status, 200);
    const scriptResponse = await fetch(origin + "/install.sh");
    assert.equal(scriptResponse.status, 200);
    assert.equal((await fetch(origin + "/server/missing.json")).status, 404);
  }
  assert.equal((await fetch(stagingOrigin + "/server/catalog.json")).status, 404);
  assert.equal((await fetch(stagingOrigin + "/install.sh")).status, 404);
  assert.equal((await fetch(stagingOrigin + "/server/missing.json")).status, 404);
  for (const origin of origins) {
    const installer = await fetch(origin + "/autopilot/install.sh", {
      headers: { "x-oc-preview-test": "deny", "x-preview-test": "deny" },
    });
    assert.equal(installer.status, 200);
    assert.match(await installer.text(), /^#!\/usr\/bin\/env bash/m);

    const manifest = await fetch(origin + "/autopilot/release.json");
    assert.equal(manifest.status, 200);
    assert.equal((await manifest.json()).schema, "oc.autopilot-native-publication/2");
    assert.equal((await fetch(origin + "/autopilot/release.json.sig")).status, 200);
    const archive = await fetch(origin + "/autopilot/oc-autopilot-0.1.0-linux-x86_64.tar.xz", {
      headers: { Range: "bytes=0-31" },
    });
    assert.equal(archive.status, 206);
    assert.equal(archive.headers.get("content-type"), "application/x-xz");
    assert.equal(archive.headers.get("content-disposition"), 'attachment; filename="oc-autopilot-0.1.0-linux-x86_64.tar.xz"');
    assert.equal((await archive.arrayBuffer()).byteLength, 32);
    assert.equal((await fetch(origin + "/autopilot/unknown.tar.xz")).status, 404);
  }
  const denyHeaders = { "x-oc-preview-test": "deny", "x-preview-test": "deny" };
  const deniedUnified = await fetch(origins[0] + "/autopilot/release.json", { headers: denyHeaders });
  assert.equal(deniedUnified.status, 200);
  assert.equal((await deniedUnified.json()).schema, "oc.autopilot-native-publication/2");
  const deniedFallback = await fetch(origins[1] + "/autopilot/release.json", { headers: denyHeaders });
  assert.equal(deniedFallback.status, 200);
  assert.equal((await deniedFallback.json()).schema, "oc.autopilot-native-publication/2");
  for (const origin of origins) {
    assert.equal((await fetch(origin + "/autopilot")).status, 404);
    assert.equal((await fetch(origin + "/autopilot/oc-autopilot-0.1.0.tar.gz")).status, 404);
  }
  for (const origin of origins) {
    const response = await fetch(origin + "/downloads/catalog.json");
    assert.equal(response.status, 200);
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.deepEqual(await response.json(), catalog);
    for (const artifact of catalog.artifacts) {
      const url = `/downloads/oc/${catalog.version}/${artifact.filename}`;
      const download = await fetch(origin + url, { headers: { Range: "bytes=0-63" } });
      assert.equal(download.status, artifact.available ? 206 : 404);
      if (!artifact.available) continue;
      assert.equal(download.headers.get("content-type"), artifact.contentType);
      assert.equal(download.headers.get("content-length"), "64");
      assert.equal(download.headers.get("content-range"), `bytes 0-63/${artifact.size}`);
      assert.equal(download.headers.get("content-disposition"), `attachment; filename="${artifact.filename}"`);
      assert.equal(download.headers.get("cache-control"), "public, max-age=31536000, immutable");
      assert.equal(download.headers.get("x-content-type-options"), "nosniff");
      assert.equal((await download.arrayBuffer()).byteLength, 64);
      const head = await fetch(origin + url, { method: "HEAD" });
      assert.equal(head.status, 200);
      assert.equal(head.headers.get("content-length"), String(artifact.size));
    }
    assert.equal((await fetch(origin + "/downloads/not-published.exe")).status, 404);
    assert.equal((await fetch(origin + `/downloads/oc/${catalog.version}/unknown.dmg`)).status, 404);
  }
  const stagedHome = await fetch(stagingOrigin + "/");
  assert.equal(stagedHome.status, 200);
  assert.match(stagedHome.headers.get("x-robots-tag"), /noindex/);
  assert.match(await stagedHome.text(), /Keep the work/);
  const stagedCatalog = await fetch(stagingOrigin + "/downloads/catalog.json");
  assert.equal(stagedCatalog.status, 200);
  assert.deepEqual(await stagedCatalog.json(), catalog);
  for (const artifact of catalog.artifacts) {
    const url = `/downloads/oc/${catalog.version}/${artifact.filename}`;
    const download = await fetch(stagingOrigin + url, { headers: { Range: "bytes=0-63" } });
    assert.equal(download.status, artifact.available ? 206 : 404);
    if (!artifact.available) continue;
    assert.equal(download.headers.get("content-type"), artifact.contentType);
    assert.equal(download.headers.get("content-disposition"), `attachment; filename="${artifact.filename}"`);
    assert.equal(download.headers.get("content-range"), `bytes 0-63/${artifact.size}`);
  }
  assert.equal((await fetch(stagingOrigin + "/downloads/not-published.exe")).status, 404);
  assert.equal((await fetch(stagingOrigin + "/contextoctopus/favicon.svg")).status, 200);
  assert.equal((await fetch(stagingOrigin + "/contextoctopus/site.webmanifest")).status, 200);
  assert.equal((await fetch(stagingOrigin + "/account")).status, 404);
  assert.deepEqual(await (await fetch(stagingOrigin + "/api/me")).json(), { authed: false });
  const account = await fetch(origins[0] + "/account?advanced=server");
  assert.equal(account.status, 200);
  assert.match(await account.text(), /<title>My OC · ContextOctopus<\/title>/);
  const retired = await fetch(origins[0] + "/desktop-auth?request=opaque-test-id", { redirect: "manual" });
  assert.equal(retired.status, 308);
  assert(retired.headers.get("location").endsWith("/account"));
  for (const origin of origins) {
    const desktop = await fetch(origin + "/cockpit?surface=desktop");
    assert.equal(desktop.status, 200);
    assert.match(await desktop.text(), /Independent client route fixture/);
    assert.match(desktop.headers.get("cache-control"), /no-store/);
    const web = await fetch(origin + "/cockpit");
    assert.equal(web.status, 200);
    assert.match(await web.text(), /Application route fixture/);
    const asset = await fetch(origin + "/_oc_desktop/assets/client.js");
    assert.equal(asset.status, 200);
    assert.match(asset.headers.get("cache-control"), /immutable/);
    assert.match(await asset.text(), /independent/);
    assert.equal((await fetch(origin + "/_oc_desktop/assets/missing.js")).status, 404);
  }
  const legacy = await fetch(origins[0] + "/app?claim=test", { redirect: "manual" });
  assert.equal(legacy.status, 308);
  assert(legacy.headers.get("location").endsWith("/account?claim=test"));
  const start = await fetch(origins[0] + "/start", { redirect: "manual" });
  assert.equal(start.status, 308);
  assert(start.headers.get("location").endsWith("/#downloads"));
  // With no identity service in this isolated container, reaching its proxy must be a 502, not SPA success.
  assert.equal((await fetch(origins[0] + "/api/native-auth/request?request=opaque-test-id")).status, 502);
  await rm(resolve(scratch, "desktop", "index.html"));
  const missingClient = await fetch(origins[0] + "/cockpit?surface=desktop");
  assert.equal(missingClient.status, 503);
  assert.match(await missingClient.text(), /desktop UI is not deployed/);
  console.log("✓ Isolated Nginx: unified/recovery/staging native bytes and fail-closed routes; Account/native approval SPA routes; legacy redirects; identity API proxy");
} catch (error) {
  console.error(output);
  throw error;
} finally {
  if (processHandle) {
    spawnSync("docker", ["stop", "--time", "1", name], { stdio: "ignore", windowsHide: true });
    await new Promise((resolve) => processHandle.exitCode !== null ? resolve() : processHandle.once("exit", resolve));
  }
  await rm(scratch, { recursive: true, force: true });
}
