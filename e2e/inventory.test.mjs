import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { validateInventory } from "./validate-inventory.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));
const load = (name) => JSON.parse(readFileSync(new URL(`${name}-manifest.json`, import.meta.url), "utf8"));
const run = (...args) => execFileSync(process.execPath, args, { cwd: root, encoding: "utf8" });

test("accounting retains two retired Journeys and six native Cases, not passes", () => {
  const result = validateInventory();
  assert.equal(result.total_journeys, 15);
  assert.equal(result.runnable_journeys, 13);
  assert.equal(result.retired_native_cases, 6);
  assert.equal(result.total_cases, 67);
  assert.equal(result.total_cases, result.runnable_cases + 6);
  assert.equal(result.passed_cases, null);
});

test("missing archives, omitted Cases and executable reclassification fail closed", () => {
  for (const mutate of [
    (c) => { c.retired_journeys[0].archive = "hermes/ui/legacy/tests/wrong.txt"; },
    (c) => { c.retired_journeys[0].cases.pop(); },
    (c) => { c.retired_journeys[0].cases[0].state = "covered"; },
    (c) => { c.journeys.push(c.retired_journeys[0]); },
    (c) => { c.capabilities[0].journeys.push("J13"); },
  ]) {
    const coverage = load("coverage");
    mutate(coverage);
    assert.throws(() => validateInventory(coverage, load("migration")));
  }
});

test("legacy selection rejects retired native Journey and Case IDs explicitly", () => {
  for (const [profile, id] of [["journey", "J05"], ["journey", "J13"], ["case", "C040"], ["case", "C121"]]) {
    const result = spawnSync(process.execPath, ["e2e/select.mjs", profile, id, "contract"], { cwd: root, encoding: "utf8" });
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /retired-native \/ moved-independent/);
  }
});

test("dry plans retain generic work, approvals and remote-control selection", () => {
  const plan = JSON.parse(run("e2e/plan.mjs", "release", "--all", "--plan"));
  const ids = plan.phases.flatMap((phase) => phase.journeys);
  for (const id of ["J03", "J04", "J06", "J07", "J11", "J12", "J14"]) assert(ids.includes(id));
  assert(!ids.includes("J05") && !ids.includes("J13"));
  assert.deepEqual(plan.retired_native_obligations.sort(), ["J05", "J13"]);
  const feature = JSON.parse(run("e2e/plan.mjs", "review", "--feature", "conversation-control", "--plan"));
  assert.deepEqual(feature.phases.find((phase) => phase.target === "full").journeys, ["J11", "J12"]);
  assert.match(run("e2e/select.mjs", "journey", "J04", "contract"), /journey:j04/);
});
