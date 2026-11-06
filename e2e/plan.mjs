import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { validateInventory } from "./validate-inventory.mjs";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const manifest = JSON.parse(readFileSync(resolve(root, "e2e/coverage-manifest.json"), "utf8"));
const coverageAccounting = validateInventory(manifest);
const [action = "check", ...argv] = process.argv.slice(2);
const actions = new Set(["check", "release", "review"]);
if (!actions.has(action)) throw new Error(`unknown E2E action: ${action}`);

let all = false;
let printOnly = false;
let feature = "";
for (let index = 0; index < argv.length; index += 1) {
  const value = argv[index];
  if (value === "--all") all = true;
  else if (value === "--plan") printOnly = true;
  else if (value === "--feature") {
    feature = argv[index + 1] ?? "";
    index += 1;
  } else throw new Error(`unsupported ${action} option: ${value}`);
}
if (all && feature) throw new Error("--all and --feature cannot be combined");

function git(args) {
  try { return execFileSync("git", args, { cwd: root, encoding: "utf8" }).trim().split("\n").filter(Boolean); }
  catch { return []; }
}

function globMatches(pattern, path) {
  const source = pattern.replace(/[.+^${}()|[\]\\]/g, "\\$&").replaceAll("**", "§§").replaceAll("*", "[^/]*").replaceAll("§§", ".*");
  return new RegExp(`^${source}$`).test(path);
}

function noProductImpact(path) {
  return /^(?:docs\/|e2e\/|tools\/verification\/|cockpit\/web-next\/e2e-system\/|cockpit\/web-next\/scripts\/check-system-e2e\.mjs$|\.github\/|output\/|\.ua\/|README(?:\.md)?$|\.gitignore$)/.test(path)
    || /\.md$/.test(path);
}

function expandDependencies(ids) {
  const selected = new Set(ids);
  let changed = true;
  while (changed) {
    changed = false;
    for (const capability of manifest.capabilities ?? []) {
      if (!selected.has(capability.id)) continue;
      for (const dependency of capability.depends_on ?? []) {
        if (!selected.has(dependency)) {
          selected.add(dependency);
          changed = true;
        }
      }
    }
  }
  return selected;
}

function unique(values) { return [...new Set(values)]; }
function byId(id) { return manifest.capabilities.find((item) => item.id === id); }
function journeyById(id) { return manifest.journeys.find((item) => item.id === id); }
function grepFor(ids, mode) {
  const tags = ids.map((id) => `@journey:${id.toLowerCase()}`);
  if (!tags.length) return "(?!)";
  return `(?=.*(?:${tags.join("|")}))(?=.*@mode:${mode})`;
}

let directIds;
let changedPaths = [];
let reasons = {};
if (feature) {
  if (!byId(feature)) throw new Error(`unknown user feature: ${feature}`);
  directIds = [feature];
  reasons = { [feature]: ["explicit feature selection"] };
} else if (all) {
  directIds = manifest.capabilities.map((item) => item.id);
  reasons = Object.fromEntries(directIds.map((id) => [id, ["all supported user features"]]));
} else {
  const base = process.env.OC_E2E_BASE_REF ?? "origin/master";
  changedPaths = unique([
    ...git(["diff", "--name-only", `${base}...HEAD`]),
    ...git(["diff", "--name-only"]),
    ...git(["diff", "--name-only", "--cached"]),
    ...git(["ls-files", "--others", "--exclude-standard"]),
  ]);
  const unmapped = changedPaths.filter((path) => !noProductImpact(path)
    && !(manifest.capabilities ?? []).some((item) => item.paths.some((pattern) => globMatches(pattern, path))));
  if (unmapped.length) {
    throw new Error(`product paths have no E2E capability mapping: ${unmapped.join(", ")}`);
  }
  directIds = unique((manifest.capabilities ?? []).flatMap((capability) => {
    const matched = changedPaths.filter((path) => capability.paths.some((pattern) => globMatches(pattern, path)));
    if (!matched.length) return [];
    reasons[capability.id] = matched;
    return [capability.id];
  }));
  if (!directIds.length) {
    const plan = { schema_version: "oc.e2e-plan/1", action, print_only: printOnly, state: "no-product-impact", changed_paths: changedPaths, capabilities: [], phases: [], reasons: {}, coverage_accounting: coverageAccounting };
    process.stdout.write(`${JSON.stringify(plan, null, 2)}\n`);
    process.exit(0);
  }
}

const capabilityIds = [...expandDependencies(directIds)];
for (const id of capabilityIds) {
  if (directIds.includes(id)) continue;
  reasons[id] = ["required dependency of selected user feature"];
}
const capabilityJourneys = unique(capabilityIds.flatMap((id) => byId(id)?.journeys ?? []));
const baseline = all ? [] : ["J01"];
const preflightJourneys = unique([...capabilityJourneys, ...baseline])
  .filter((id) => journeyById(id)?.modes.includes("contract"));
const selectedCapabilities = directIds.map(byId).filter(Boolean);
const reviewJourneys = unique(selectedCapabilities.flatMap((item) => item.review_journeys ?? []));
const unsupportedReview = action === "review" && !all
  ? selectedCapabilities.filter((item) => !(item.review_journeys ?? []).length).map((item) => item.id)
  : [];
if (unsupportedReview.length) {
  throw new Error(`online review is not yet available for: ${unsupportedReview.join(", ")}`);
}
const fullJourneys = action === "review"
  ? reviewJourneys
  : unique(capabilityJourneys.filter((id) => journeyById(id)?.modes.includes("full")));

const phases = [];
if (action === "check" || action === "release" || action === "review") {
  if (preflightJourneys.length) phases.push({ target: "contract", journeys: preflightJourneys, grep: grepFor(preflightJourneys, "contract") });
}
if ((action === "release" || action === "review") && fullJourneys.length) {
  phases.push({ target: "full", journeys: fullJourneys, grep: grepFor(fullJourneys, "full") });
}
if (action === "review" && !fullJourneys.length) throw new Error("online review selected no live-qualified Journey");

const plan = {
  schema_version: "oc.e2e-plan/1",
  action,
  print_only: printOnly,
  changed_paths: changedPaths,
  direct_capabilities: directIds,
  capabilities: capabilityIds,
  capability_titles: Object.fromEntries(capabilityIds.map((id) => [id, byId(id)?.title ?? id])),
  reasons,
  data_policy: action === "review" ? "retain-until-review" : "ephemeral",
  coverage_accounting: coverageAccounting,
  retired_native_obligations: unique(capabilityIds.flatMap((id) => byId(id)?.retired_journeys ?? [])),
  phases,
};
process.stdout.write(`${JSON.stringify(plan, null, 2)}\n`);
