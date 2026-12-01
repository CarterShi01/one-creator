import { readFile, readdir } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";
import YAML from "yaml";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const repository = resolve(root, "../..");
const failures = [];
const read = (path) => readFile(resolve(root, path), "utf8");

const surfaces = YAML.parse(await read("surfaces.yaml"));
const actions = YAML.parse(await read("migration/action-inventory.yaml"));
const decisions = YAML.parse(await read("migration/decisions.yaml"));
const routes = JSON.parse(await read("migration/route-fixtures.json"));

for (const surface of surfaces.surfaces) {
  if (surface.status !== "complete") failures.push(`${surface.id}: release status is ${surface.status}, expected complete`);
  if (!new Set(["migrate", "provider"]).has(surface.migration)) failures.push(`${surface.id}: unresolved disposition ${surface.migration}`);
  if (surface.migration === "provider") failures.push(`${surface.id}: undeclared provider boundary`);
}
for (const action of actions.actions) {
  if (!new Set(["migrate", "provider"]).has(action.migration)) failures.push(`${action.id}: unresolved disposition ${action.migration}`);
  if (!action.authority || !action.risk) failures.push(`${action.id}: release authority/risk is incomplete`);
}
if (decisions.counts.unknown !== 0 || decisions.open_unknowns.length !== 0) failures.push("migration unknowns remain open");

const routeIds = routes.fixtures.map((fixture) => fixture.id);
const canonicalPairs = routes.fixtures.map((fixture) => `${fixture.input}\u0000${fixture.canonical}`);
if (new Set(routeIds).size !== routeIds.length) failures.push("route fixture ids are not unique");
if (new Set(canonicalPairs).size !== canonicalPairs.length) failures.push("route fixture pairs are not unique");

const nginx = await readFile(resolve(repository, "official/site/operations/oc-cockpit-next-app.conf"), "utf8");
for (const directive of ["default-src 'self'", "object-src 'none'", "frame-ancestors 'self'", "worker-src 'self'", "manifest-src 'self'", "media-src 'self' blob:", "X-Content-Type-Options nosniff", "Referrer-Policy strict-origin-when-cross-origin", "microphone=(self)"]) {
  if (!nginx.includes(directive)) failures.push(`nginx security policy is missing: ${directive}`);
}
const hstsDirective = 'add_header Strict-Transport-Security "max-age=31536000" always;';
const locationBlocks = [...nginx.matchAll(/^location\s+([^\{]+)\{([\s\S]*?)^\}/gm)];
for (const [, location, body] of locationBlocks) {
  if (body.includes("add_header ") && !body.includes(hstsDirective)) {
    failures.push(`Cockpit location ${location.trim()} resets add_header inheritance without retaining HSTS`);
  }
}
if (!nginx.includes(hstsDirective)) {
  failures.push("Cockpit server policy is missing HSTS");
}
for (const policy of ["location = /sw.js", "Service-Worker-Allowed", "location = /manifest.webmanifest"]) {
  if (!nginx.includes(policy)) failures.push(`PWA delivery policy is missing: ${policy}`);
}

const worker = await read("src/pwa/sw.js");
const workerPolicy = await read("src/pwa/policy.js");
if (!workerPolicy.includes('path.startsWith("/v1/")') || !worker.includes("appShellNavigation(url)") || /cache\.put\([^\n]*(?:api|v1)/i.test(worker)) {
  failures.push("service worker does not fail closed around Authority API traffic");
}

for (const deferred of ["ios-next", "windows-next"]) {
  try {
    await readdir(resolve(repository, "frontend", deferred));
    failures.push(`deferred native project is present: frontend/${deferred}`);
  } catch (error) {
    if (error?.code !== "ENOENT") throw error;
  }
}

const secretPatterns = [
  ["private key", /-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----/],
  ["AWS access key", /\bAKIA[0-9A-Z]{16}\b/],
  ["GitHub token", /\bgh[pousr]_[A-Za-z0-9_]{30,}\b/],
  ["Slack token", /\bxox[baprs]-[A-Za-z0-9-]{20,}\b/],
  ["Google API key", /\bAIza[0-9A-Za-z_-]{35}\b/],
];
const tracked = execFileSync("git", ["ls-files", "--cached", "--others", "--exclude-standard", "-z"], { cwd: repository }).toString("utf8").split("\u0000").filter(Boolean);
for (const trackedPath of tracked) {
  if (trackedPath.includes("/migration/sbom.cdx.json") || trackedPath.includes("/node_modules/")) continue;
  let content;
  try { content = await readFile(resolve(repository, trackedPath), "utf8"); } catch { continue; }
  for (const [label, pattern] of secretPatterns) {
    if (pattern.test(content)) failures.push(`${trackedPath}: possible ${label}`);
  }
}

if (failures.length) {
  process.stderr.write(`${failures.map((failure) => `✗ ${failure}`).join("\n")}\n`);
  process.exitCode = 1;
} else {
  process.stdout.write(`✓ release audit: ${surfaces.surfaces.length} complete Surfaces, ${actions.actions.length} classified actions, ${routes.fixtures.length} stable routes, no high-confidence tracked secrets\n`);
}
