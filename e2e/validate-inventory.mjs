import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const load = (name) => JSON.parse(readFileSync(resolve(root, `e2e/${name}-manifest.json`), "utf8"));

// Archive accounting supplements, never relaxes, check-system-e2e's executable
// spec checks. Keep this offline: no backend, browser, model or fixture mutation.
export function validateInventory(coverage = load("coverage"), migration = load("migration")) {
  const active = new Map(coverage.journeys.map((item) => [item.id, item]));
  const retired = new Map();
  const caseIds = new Set(coverage.journeys.flatMap((item) => item.cases.map((entry) => entry.id)));
  const expected = new Map([
    ["J05", ["resident-control-loop", ["C040", "C041", "C042", "C043"]]],
    ["J13", ["conversation-context-control", ["C120", "C121"]]],
  ]);
  for (const [id, [name, cases]] of expected) {
    const entries = (coverage.retired_journeys ?? []).filter((item) => item.id === id);
    assert.equal(entries.length, 1, `${id}: retain exactly one retired native obligation`);
    const item = entries[0];
    assert(!active.has(id), `${id}: retired archive cannot be runnable coverage`);
    assert.equal(item.state, "retired-native");
    assert.equal(item.disposition, "moved-independent");
    assert.equal(item.original_spec, `cockpit/web-next/e2e-system/journeys/assistant/${name}.spec.ts`);
    assert.equal(item.archive, `hermes/ui/legacy/tests/${name}.spec.ts.txt`);
    assert(!existsSync(resolve(root, item.original_spec)), `${id}: original executable still exists`);
    const archive = readFileSync(resolve(root, item.archive), "utf8");
    assert(archive.includes(`id: "${id}"`), `${id}: wrong archived Journey`);
    assert.deepEqual(item.cases.map((entry) => entry.id), cases, `${id}: native Case denominator changed`);
    assert(!item.spec && !item.modes && !item.evidence, `${id}: archive must not claim execution evidence`);
    for (const entry of item.cases) {
      assert.equal(entry.state, "retired-native");
      assert(!caseIds.has(entry.id), `${entry.id}: retired Case counted as executable`);
      assert(archive.includes(entry.id), `${entry.id}: absent from archive`);
      caseIds.add(entry.id);
    }
    for (const target of item.related_public_journeys) assert(active.has(target), `${id}: missing public Journey ${target}`);
    retired.set(id, item);
  }
  assert.equal(coverage.retired_journeys.length, expected.size);
  assert.equal(migration.retired_journeys?.length, retired.size);
  for (const item of migration.retired_journeys ?? []) {
    const source = retired.get(item.id);
    assert(source, `${item.id}: unknown migration retirement`);
    for (const key of ["state", "disposition", "archive"]) assert.equal(item[key], source[key]);
    assert(!migration.journeys.some((entry) => entry.id === item.id), `${item.id}: retirement still in migration execution list`);
    assert(migration.migration_inventory.some((entry) => entry.source === source.original_spec
      && entry.current === source.archive && entry.classification === "retired-native-moved-independent"
      && entry.targets.length === 0 && entry.retired_targets?.includes(item.id)), `${item.id}: missing physical move inventory`);
  }
  for (const item of migration.migration_inventory) {
    for (const id of item.targets) assert(active.has(id), `${item.source}: non-runnable target ${id}`);
    for (const id of item.retired_targets ?? []) assert(retired.has(id), `${item.source}: unknown retired target ${id}`);
  }
  for (const item of coverage.capabilities) {
    for (const id of [...item.journeys, ...item.review_journeys]) assert(active.has(id), `${item.id}: non-runnable Journey ${id}`);
    for (const id of item.retired_journeys ?? []) assert(retired.has(id), `${item.id}: unknown retired Journey ${id}`);
  }
  for (const item of coverage.journeys) {
    if (item.coverage_change) {
      assert(item.coverage_change.archive.endsWith(".txt"));
      assert(existsSync(resolve(root, item.coverage_change.archive)), `${item.id}: prior assertion archive missing`);
      assert(item.coverage_change.note, `${item.id}: semantic coverage change must be explicit`);
    }
  }
  // Generic approval, work and remote-control journeys are not native UI debt.
  for (const id of ["J03", "J04", "J06", "J07", "J11", "J12", "J14"]) assert(active.has(id), `${id}: generic Journey removed`);
  const runnableCases = coverage.journeys.flatMap((item) => item.cases).length;
  const retiredCases = [...retired.values()].flatMap((item) => item.cases).length;
  return {
    total_journeys: active.size + retired.size,
    runnable_journeys: active.size,
    retired_native_journeys: retired.size,
    total_cases: runnableCases + retiredCases,
    runnable_cases: runnableCases,
    retired_native_cases: retiredCases,
    passed_cases: null,
    note: "Inventory only, not test results; retired native Cases remain in total obligations and never count as passed.",
  };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.stdout.write(`${JSON.stringify(validateInventory(), null, 2)}\n`);
}