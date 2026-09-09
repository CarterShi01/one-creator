import { readFile, readdir, stat } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import YAML from "yaml";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const readYaml = async (path) => YAML.parse(await readFile(resolve(root, path), "utf8"));
const readJson = async (path) => JSON.parse(await readFile(resolve(root, path), "utf8"));

const surfacesDoc = await readYaml("surfaces.yaml");
const actionsDoc = await readYaml("migration/action-inventory.yaml");
const decisionsDoc = await readYaml("migration/decisions.yaml");
const routesDoc = await readJson("migration/route-fixtures.json");
const baseline = await readJson("migration/legacy-baseline.json");
const requireEvidence = process.argv.includes("--require-evidence");

const failures = [];
const surfaceIds = surfacesDoc.surfaces.map((surface) => surface.id);
const actionIds = actionsDoc.actions.map((action) => action.id);
const routeParamSet = new Set(routesDoc.route_params);

const duplicates = (items) => [...new Set(items.filter((item, index) => items.indexOf(item) !== index))];
if (duplicates(surfaceIds).length) failures.push(`duplicate Surface ids: ${duplicates(surfaceIds).join(", ")}`);
if (duplicates(actionIds).length) failures.push(`duplicate action ids: ${duplicates(actionIds).join(", ")}`);

const knownSurfaces = new Set(surfaceIds);
const knownActions = new Set(actionIds);
for (const surface of surfacesDoc.surfaces) {
  if (!surfacesDoc.support_states.includes(surface.status)) failures.push(`${surface.id}: invalid status ${surface.status}`);
  if (!surface.canonical_route || !surface.legacy_match || !surface.floorplan) failures.push(`${surface.id}: incomplete route/floorplan contract`);
  for (const action of surface.actions ?? []) {
    if (!knownActions.has(action)) failures.push(`${surface.id}: unknown action ${action}`);
  }
}

for (const action of actionsDoc.actions) {
  if (!action.authority || !action.migration) failures.push(`${action.id}: missing authority or migration decision`);
}

for (const fixture of routesDoc.fixtures) {
  if (!knownSurfaces.has(fixture.surface)) failures.push(`${fixture.id}: unknown Surface ${fixture.surface}`);
  const parsed = new URL(fixture.input, "https://oc.enjoyapier.cloud");
  for (const key of parsed.searchParams.keys()) {
    if (!routeParamSet.has(key)) failures.push(`${fixture.id}: unregistered route param ${key}`);
  }
}

if (decisionsDoc.counts.unknown !== 0 || decisionsDoc.open_unknowns.length !== 0) {
  failures.push("M0 still contains unresolved migration decisions");
}

if (baseline.captured_before_next !== true || !baseline.captured_at) {
  failures.push("legacy baseline metadata does not identify a pre-Next capture");
}
for (const [name, source] of Object.entries(baseline.sources ?? {})) {
  try {
    await stat(resolve(root, source));
  } catch {
    failures.push(`legacy baseline source is unavailable (${name}): ${source}`);
  }
}

if (requireEvidence) {
  const baselinePath = resolve(root, baseline.visual.path);
  try {
    const images = (await readdir(baselinePath)).filter((file) => file.endsWith(".png"));
    if (images.length !== baseline.visual.expected_image_count) {
      failures.push(`legacy baseline has ${images.length} images, expected ${baseline.visual.expected_image_count}`);
    }
  } catch {
    failures.push(`legacy baseline path is unavailable: ${baseline.visual.path}`);
  }

  const supplementalBaselinePath = resolve(root, baseline.visual.supplemental_deep_path);
  try {
    const images = (await readdir(supplementalBaselinePath)).filter((file) => file.endsWith(".png"));
    if (images.length !== baseline.visual.supplemental_expected_image_count) {
      failures.push(`deep Legacy baseline has ${images.length} images, expected ${baseline.visual.supplemental_expected_image_count}`);
    }
  } catch {
    failures.push(`deep Legacy baseline path is unavailable: ${baseline.visual.supplemental_deep_path}`);
  }

  for (const evidence of [baseline.quality.a11y_report, baseline.quality.legacy_test_result, baseline.bundle.entry_html]) {
    try {
      await stat(resolve(root, evidence));
    } catch {
      failures.push(`baseline evidence is unavailable: ${evidence}`);
    }
  }
}

if (failures.length) {
  process.stderr.write(`${failures.map((item) => `✗ ${item}`).join("\n")}\n`);
  process.exitCode = 1;
} else {
  process.stdout.write(`✓ M0 migration control plane: ${surfaceIds.length} Surfaces, ${actionIds.length} actions, ${routesDoc.fixtures.length} route fixtures${requireEvidence ? ", strict Legacy evidence" : ", reproducible metadata"}\n`);
}
