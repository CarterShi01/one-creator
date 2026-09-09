import { access, readFile, readdir } from "node:fs/promises";
import { dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const webNext = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repo = resolve(webNext, "../..");
const systemRoot = resolve(webNext, "e2e-system");
const failures = [];

async function exists(path) {
  try { await access(path); return true; } catch { return false; }
}

async function filesBelow(root) {
  const entries = await readdir(root, { withFileTypes: true });
  const nested = await Promise.all(entries.map(async (entry) => {
    const path = resolve(root, entry.name);
    return entry.isDirectory() ? filesBelow(path) : [path];
  }));
  return nested.flat();
}

const systemFiles = (await filesBelow(systemRoot)).filter((path) => /\.(?:ts|tsx|js|mjs)$/.test(path));
const forbiddenBrowserFakes = [
  [/(?:page|context)\.route\s*\(/, "browser route interception"],
  [/routeFromHAR\s*\(/, "HAR replay"],
  [/mockM\d*Api\s*\(/, "mock API fixture"],
];
for (const path of systemFiles) {
  const source = await readFile(path, "utf8");
  for (const [pattern, label] of forbiddenBrowserFakes) {
    if (pattern.test(source)) failures.push(`${relative(repo, path)}: forbidden ${label}`);
  }
}

for (const oldPath of [
  "cockpit/web/e2e", "cockpit/web-next/e2e", "e2e/golden", "e2e/capability",
]) {
  if (await exists(resolve(repo, oldPath))) failures.push(`${oldPath}: retired E2E namespace still exists`);
}

for (const packagePath of ["cockpit/web/package.json", "cockpit/web-next/package.json"]) {
  const document = JSON.parse(await readFile(resolve(repo, packagePath), "utf8"));
  for (const name of Object.keys(document.scripts ?? {})) {
    if (/(^|:)e2e(?::|$)/i.test(name)) failures.push(`${packagePath}: secondary E2E script ${name}`);
  }
}

const migration = JSON.parse(await readFile(resolve(repo, "e2e/migration-manifest.json"), "utf8"));
if (migration.schema_version !== "oc.e2e-migration/1") failures.push("migration manifest schema is not supported");
const journeyIds = new Set((migration.journeys ?? []).map((journey) => journey.id));
const inventorySources = new Set();
for (const item of migration.migration_inventory ?? []) {
  if (!item.source || !item.current || !item.classification || !Array.isArray(item.targets)) {
    failures.push("migration inventory entry is incomplete");
    continue;
  }
  if (inventorySources.has(item.source)) failures.push(`duplicate migration source: ${item.source}`);
  inventorySources.add(item.source);
  if (await exists(resolve(repo, item.source))) failures.push(`retired migration source still exists: ${item.source}`);
  if (!await exists(resolve(repo, item.current))) failures.push(`migration target missing: ${item.current}`);
  for (const target of item.targets) {
    if (!journeyIds.has(target)) failures.push(`${item.source}: unknown target Journey ${target}`);
  }
}
for (const suite of migration.reclassified_suites ?? []) {
  if (!await exists(resolve(repo, String(suite.path ?? "")))) failures.push(`migration path missing: ${suite.path}`);
}
for (const journey of migration.journeys ?? []) {
  if (journey.state === "covered" && !await exists(resolve(repo, String(journey.spec ?? "")))) {
    failures.push(`${journey.id}: covered journey has no executable spec`);
  }
}

const sensitivePattern = /(?:sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|Bearer\s+eyJ[A-Za-z0-9._-]+)/;
for (const path of [
  ...systemFiles,
  resolve(repo, "e2e/system/stack.mjs"),
  resolve(repo, "e2e/system/seed.py"),
  resolve(repo, "e2e/run.sh"),
  resolve(repo, "e2e/migration-manifest.json"),
]) {
  if (sensitivePattern.test(await readFile(path, "utf8"))) failures.push(`${relative(repo, path)}: credential-shaped literal`);
}

if (failures.length) {
  process.stderr.write(`${failures.join("\n")}\n`);
  process.exit(1);
}
process.stdout.write(`System E2E architecture: one Cockpit Next entry, ${systemFiles.length} source file(s), no browser API interception\n`);
