import { readFile } from "node:fs/promises";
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
  const parsed = new URL(fixture.input, "https://oc.example");
  for (const key of parsed.searchParams.keys()) {
    if (!routeParamSet.has(key)) failures.push(`${fixture.id}: unregistered route param ${key}`);
  }
}

// surfaces.yaml is maintained by hand; it must agree with the routing code
// (frontend-core) that the product actually runs. Route fixtures are checked
// against the same code.
const core = await loadFrontendCore();
if (core) {
  const { SURFACE_MANIFEST, canonicalizeRoute, resolveSurface } = core;
  const manifestIds = SURFACE_MANIFEST.map((surface) => surface.id);
  if (manifestIds.join(",") !== surfaceIds.join(",")) failures.push(`surfaces.yaml ids/order differ from frontend-core: ${surfaceIds.join(",")} vs ${manifestIds.join(",")}`);
  for (const surface of surfacesDoc.surfaces) {
    const definition = SURFACE_MANIFEST.find((item) => item.id === surface.id);
    if (!definition) continue;
    if (definition.floorplan !== surface.floorplan) failures.push(`${surface.id}: floorplan ${surface.floorplan}, frontend-core says ${definition.floorplan}`);
    if ([...definition.routeParams].join(",") !== (surface.route_params ?? []).join(",")) failures.push(`${surface.id}: route_params differ from frontend-core (${definition.routeParams.join(",")})`);
    if ([...definition.platforms].join(",") !== (surface.platforms ?? []).join(",")) failures.push(`${surface.id}: platforms differ from frontend-core (${definition.platforms.join(",")})`);
    if (!surface.canonical_route.startsWith("/cockpit?")) failures.push(`${surface.id}: canonical_route must be a /cockpit address`);
    else if (resolveSurface(surface.canonical_route).surfaceId !== surface.id) failures.push(`${surface.id}: canonical_route resolves to ${resolveSurface(surface.canonical_route).surfaceId}`);
  }
  for (const fixture of routesDoc.fixtures) {
    const canonical = canonicalizeRoute(fixture.input).href;
    if (canonical !== fixture.canonical) failures.push(`${fixture.id}: canonicalizes to ${canonical}, fixture says ${fixture.canonical}`);
    const surface = resolveSurface(fixture.input).surfaceId;
    if (surface !== fixture.surface) failures.push(`${fixture.id}: resolves to ${surface}, fixture says ${fixture.surface}`);
  }
}

async function loadFrontendCore() {
  // Run through `npm run check:migration`, which strips TypeScript types; a
  // plain `node` without that flag still checks the YAML on its own.
  if (!process.execArgv.some((flag) => flag.startsWith("--experimental-strip-types"))) return null;
  const { register } = await import("node:module");
  register(new URL("../../workspace/scripts/test-loader.mjs", import.meta.url));
  return import("@frontend/frontend-core");
}

if (decisionsDoc.counts.unknown !== 0 || decisionsDoc.open_unknowns.length !== 0) {
  failures.push("M0 still contains unresolved migration decisions");
}

if (failures.length) {
  process.stderr.write(`${failures.map((item) => `✗ ${item}`).join("\n")}\n`);
  process.exitCode = 1;
} else {
  process.stdout.write(`✓ migration control plane: ${surfaceIds.length} Surfaces, ${actionIds.length} actions, ${routesDoc.fixtures.length} route fixtures${core ? " (checked against frontend-core)" : ""}\n`);
}
