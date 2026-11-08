import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdtemp, mkdir, readFile, rm, writeFile, copyFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { renderMachineRoutes } from "../personal/generate-machine-routes.mjs";

const root = new URL("../../", import.meta.url);
const dockerfile = await readFile(new URL("deployment/personal/edge.Dockerfile", root), "utf8");
const image = dockerfile.match(/^ARG EDGE_IMAGE=(\S+)$/m)?.[1];
if (!image) throw new Error("Personal Edge must declare its pinned image.");
const docker = (args) => {
  const result = spawnSync("docker", args, { encoding: "utf8", timeout: 30000, windowsHide: true });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(result.stderr || "Docker command failed.");
  return result.stdout.trim();
};
docker(["image", "inspect", image]);
const directory = await mkdtemp(join(tmpdir(), "oc-desktop-edge-"));
const name = `oc-desktop-edge-${randomUUID()}`;
let process;
let output = "";
try {
  const html = join(directory, "html");
  await mkdir(join(html, "_oc_desktop", "assets"), { recursive: true });
  await mkdir(join(html, "assets"));
  await writeFile(join(html, "index.html"), "<!doctype html><h1>Preserved Web snapshot</h1>");
  await writeFile(join(html, "_oc_desktop", "index.html"), "<!doctype html><h1>Independent desktop revision</h1>");
  await writeFile(join(html, "_oc_desktop", "assets", "client.js"), 'export const clientRevision = "new-client";');
  await writeFile(join(html, "assets", "web.js"), 'export const webRevision = "older-web";');
  const template = (await readFile(new URL("deployment/personal/nginx.conf.template", root), "utf8"))
    .replaceAll("${OC_OFFICIAL_HOME_ORIGIN}", "https://home.example")
    .replaceAll("${OC_OMNIGENT_PUBLIC_ORIGIN}", "https://workbench.example");
  await writeFile(join(directory, "default.conf"), template);
  await writeFile(join(directory, "oc-machine-routes.conf"), renderMachineRoutes(
    await readFile(new URL("cockpit/gateway/src/public-surface.generated.ts", root), "utf8"),
  ));
  await copyFile(new URL("deployment/personal/oc-app-proxy.conf", root), join(directory, "oc-app-proxy.conf"));
  const args = ["run", "--rm", "--name", name, "--publish", "127.0.0.1::8080"];
  for (const [source, target] of [
    [html, "/usr/share/nginx/html"],
    [join(directory, "default.conf"), "/etc/nginx/conf.d/default.conf"],
    [join(directory, "oc-machine-routes.conf"), "/etc/nginx/oc-machine-routes.conf"],
    [join(directory, "oc-app-proxy.conf"), "/etc/nginx/oc-app-proxy.conf"],
  ]) args.push("--mount", `type=bind,source=${source},target=${target},readonly`);
  args.push("--entrypoint", "nginx", image, "-g", "daemon off;");
  process = spawn("docker", args, { windowsHide: true });
  process.stdout.on("data", (chunk) => { output += chunk; });
  process.stderr.on("data", (chunk) => { output += chunk; });
  let origin;
  for (let attempt = 0; attempt < 50; attempt += 1) {
    if (process.exitCode !== null) throw new Error(output || "Nginx exited before readiness.");
    const port = spawnSync("docker", ["port", name, "8080/tcp"], { encoding: "utf8", windowsHide: true });
    if (port.status === 0 && port.stdout.trim()) {
      const candidate = `http://${port.stdout.trim()}`;
      try {
        if ((await fetch(`${candidate}/healthz`)).status === 200) { origin = candidate; break; }
      } catch (error) {
        if (!(error instanceof TypeError)) throw error;
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  assert(origin, `Nginx did not become ready: ${output}`);
  for (const path of ["/cockpit", "/cockpit?surface=browser", "/cockpit?surface=Desktop"]) {
    const response = await fetch(origin + path);
    assert.equal(response.status, 200);
    assert.match(await response.text(), /Preserved Web snapshot/);
  }
  const desktop = await fetch(`${origin}/cockpit?v=agent&surface=desktop`);
  assert.equal(desktop.status, 200);
  assert.match(desktop.headers.get("content-type"), /text\/html/);
  assert.match(desktop.headers.get("cache-control"), /no-store/);
  assert.match(await desktop.text(), /Independent desktop revision/);
  for (const [path, marker] of [
    ["/_oc_desktop/assets/client.js", "new-client"], ["/assets/web.js", "older-web"],
  ]) {
    const response = await fetch(origin + path);
    assert.equal(response.status, 200);
    assert.match(response.headers.get("cache-control"), /immutable/);
    assert.match(await response.text(), new RegExp(marker));
  }
  assert.equal((await fetch(`${origin}/_oc_desktop/assets/missing.js`)).status, 404);
  const account = await fetch(`${origin}/account?surface=desktop`, { redirect: "manual" });
  assert.equal(account.status, 303);
  assert.equal(account.headers.get("location"), "https://home.example/account?surface=desktop");
  await rm(join(html, "_oc_desktop", "index.html"));
  const missing = await fetch(`${origin}/cockpit?surface=desktop`);
  assert.equal(missing.status, 503);
  assert.match(await missing.text(), /desktop UI is not deployed/);
  assert.match(missing.headers.get("cache-control"), /no-store/);
  assert.match(await (await fetch(`${origin}/cockpit`)).text(), /Preserved Web snapshot/);
  console.log("Independent desktop/Web HTML and immutable assets verified; absent client fails explicitly; Account unchanged.");
} finally {
  if (process) {
    const cleanup = spawnSync("docker", ["stop", "--time", "1", name], { encoding: "utf8", windowsHide: true });
    if (cleanup.status !== 0 && !/No such container/i.test(cleanup.stderr)) throw new Error(cleanup.stderr);
    await new Promise((resolve) => process.exitCode !== null ? resolve() : process.once("exit", resolve));
  }
  await rm(directory, { recursive: true, force: true });
}
