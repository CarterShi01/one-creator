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
const systemHarnessFiles = (await filesBelow(resolve(repo, "e2e/system")))
  .filter((path) => /\.(?:py|js|mjs|ts)$/.test(path));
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

const coverage = JSON.parse(await readFile(resolve(repo, "e2e/coverage-manifest.json"), "utf8"));
if (coverage.schema_version !== "oc.system-e2e-coverage/3") failures.push("coverage manifest schema is not supported");
const coverageJourneyIds = new Set();
const coverageCaseIds = new Set();
const coverageState = new Map();
for (const journey of coverage.journeys ?? []) {
  if (!/^J\d+$/.test(String(journey.id ?? "")) || coverageJourneyIds.has(journey.id)) {
    failures.push(`invalid or duplicate coverage Journey: ${journey.id}`);
  }
  coverageJourneyIds.add(journey.id);
  if (!journey.area || !journey.risk || !Array.isArray(journey.paths) || !journey.paths.length) {
    failures.push(`${journey.id}: coverage metadata is incomplete`);
  }
  if (!Array.isArray(journey.modes) || !journey.modes.length
      || journey.modes.some((mode) => !["contract", "full"].includes(mode))) {
    failures.push(`${journey.id}: modes must explicitly contain contract and/or full`);
  }
  if (!["contract", "deployed", "real-agent"].includes(journey.evidence)) {
    failures.push(`${journey.id}: evidence must be contract, deployed or real-agent`);
  }
  if (journey.evidence === "real-agent"
      && (journey.modes.length !== 1 || journey.modes[0] !== "full")) {
    failures.push(`${journey.id}: real-agent evidence must be full-only`);
  }
  const invalidStates = (journey.cases ?? []).filter((item) => !["covered", "planned", "blocked"].includes(item.state));
  if (invalidStates.length) failures.push(`${journey.id}: unsupported Case state ${invalidStates.map((item) => item.state).join(", ")}`);
  const covered = (journey.cases ?? []).filter((item) => item.state === "covered");
  coverageState.set(journey.id, covered.length === (journey.cases ?? []).length ? "covered" : "partial");
  if (covered.length && !journey.spec) failures.push(`${journey.id}: covered Cases have no executable spec`);
  if (journey.spec && !await exists(resolve(repo, journey.spec))) failures.push(`${journey.id}: executable spec is missing`);
  if (journey.spec && await exists(resolve(repo, journey.spec))) {
    const source = await readFile(resolve(repo, journey.spec), "utf8");
    const declaredJourney = /\bid:\s*"(J\d+)"/.exec(source)?.[1];
    const declaredCases = /\bcases:\s*\[([^\]]*)\]/s.exec(source)?.[1]
      ?.match(/C\d+/g) ?? [];
    const declaredModeSource = /\bmodes:\s*\[([^\]]*)\]/s.exec(source)?.[1];
    const declaredModes = declaredModeSource?.match(/contract|full/g) ?? ["contract"];
    const declaredEvidence = /\bevidence:\s*"(contract|deployed|real-agent)"/.exec(source)?.[1] ?? "contract";
    const expectedCases = covered.map((item) => item.id);
    if (declaredJourney !== journey.id) failures.push(`${journey.id}: spec declares Journey ${declaredJourney ?? "none"}`);
    if (declaredCases.join(",") !== expectedCases.join(",")) {
      failures.push(`${journey.id}: spec Cases [${declaredCases.join(",")}] do not match covered manifest Cases [${expectedCases.join(",")}]`);
    }
    if (declaredModes.join(",") !== journey.modes.join(",")) {
      failures.push(`${journey.id}: spec modes [${declaredModes.join(",")}] do not match manifest modes [${journey.modes.join(",")}]`);
    }
    if (declaredEvidence !== journey.evidence) {
      failures.push(`${journey.id}: spec evidence ${declaredEvidence} does not match manifest evidence ${journey.evidence}`);
    }
  }
  for (const item of journey.cases ?? []) {
    if (!/^C\d+$/.test(String(item.id ?? "")) || coverageCaseIds.has(item.id)) failures.push(`invalid or duplicate coverage Case: ${item.id}`);
    coverageCaseIds.add(item.id);
    if (item.requires_real_agent === true && journey.evidence !== "real-agent") {
      failures.push(`${journey.id}/${item.id}: real Agent behavior cannot be satisfied by ${journey.evidence} evidence`);
    }
  }
}

for (const journey of migration.journeys ?? []) {
  const expected = coverageState.get(journey.id);
  if (expected && journey.state !== expected) failures.push(`${journey.id}: migration state ${journey.state} must be ${expected}`);
}

const sensitivePattern = /(?:\bsk-[A-Za-z0-9_-]{20,}|\bghp_[A-Za-z0-9]{20,}|\bBearer\s+eyJ[A-Za-z0-9._-]+)/;
for (const path of [
  ...systemFiles,
  ...systemHarnessFiles,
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
