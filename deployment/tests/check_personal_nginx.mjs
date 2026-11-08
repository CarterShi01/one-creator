import { mkdtempSync, readFileSync, writeFileSync, copyFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { randomUUID } from "node:crypto";
import { spawnSync } from "node:child_process";
import { renderMachineRoutes } from "../personal/generate-machine-routes.mjs";

const root = fileURLToPath(new URL("../../", import.meta.url));
const dockerfile = readFileSync(join(root, "deployment", "personal", "edge.Dockerfile"), "utf8");
const image = dockerfile.match(/^ARG\s+EDGE_IMAGE=(nginxinc\/nginx-unprivileged:\S+@sha256:[a-f0-9]{64})\s*$/mi)?.[1];
if (!image || !/^FROM\s+\$\{EDGE_IMAGE\}\s+AS\s+runtime\s*$/mi.test(dockerfile)) {
  throw new Error("Personal edge must use its declared pinned nginx runtime image.");
}
const inspect = spawnSync("docker", ["image", "inspect", image], { encoding: "utf8", timeout: 30000 });
if (inspect.error) throw inspect.error;
if (inspect.status !== 0) {
  if (!/No such image/i.test(inspect.stderr)) throw new Error("Docker engine is not available for the edge syntax gate.");
  const pull = spawnSync("docker", ["pull", image], { stdio: "inherit", timeout: 180000 });
  if (pull.error) throw pull.error;
  if (pull.status !== 0) throw new Error("Could not acquire the declared nginx test dependency.");
}

const directory = mkdtempSync(join(tmpdir(), "oc-nginx-check-"));
const name = `oc-nginx-check-${randomUUID()}`;
try {
  const template = readFileSync(join(root, "deployment", "personal", "nginx.conf.template"), "utf8")
    .replaceAll("${OC_OFFICIAL_HOME_ORIGIN}", "https://home.example")
    .replaceAll("${OC_OMNIGENT_PUBLIC_ORIGIN}", "https://workbench.example");
  if (template.includes("${")) throw new Error("Unrendered environment variable in the syntax fixture.");
  writeFileSync(join(directory, "default.conf"), template);
  writeFileSync(join(directory, "oc-machine-routes.conf"), renderMachineRoutes(
    readFileSync(join(root, "deployment", "personal", "public-surface.generated.ts"), "utf8"),
  ));
  copyFileSync(join(root, "deployment", "personal", "oc-app-proxy.conf"), join(directory, "oc-app-proxy.conf"));
  copyFileSync(join(root, "deployment", "personal", "oc-app-human-proxy.conf"), join(directory, "oc-app-human-proxy.conf"));
  const args = ["run", "--name", name, "--network", "none", "--entrypoint", "nginx"];
  for (const [file, destination] of [
    ["default.conf", "/etc/nginx/conf.d/default.conf"],
    ["oc-machine-routes.conf", "/etc/nginx/oc-machine-routes.conf"],
    ["oc-app-proxy.conf", "/etc/nginx/oc-app-proxy.conf"],
    ["oc-app-human-proxy.conf", "/etc/nginx/oc-app-human-proxy.conf"],
  ]) args.push("--mount", `type=bind,source=${join(directory, file)},target=${destination},readonly`);
  const result = spawnSync("docker", [...args, image, "-t"], { encoding: "utf8", timeout: 60000 });
  process.stdout.write(result.stdout || "");
  process.stderr.write(result.stderr || "");
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error("Pinned nginx rejected the generated Personal config.");
} finally {
  try {
    const cleanup = spawnSync("docker", ["rm", "-f", name], { encoding: "utf8", timeout: 30000 });
    if (cleanup.error) throw cleanup.error;
    if (cleanup.status !== 0 && !/No such container/i.test(cleanup.stderr)) {
      throw new Error("Could not remove the explicitly owned syntax-check container.");
    }
  } finally { rmSync(directory, { recursive: true }); }
}
