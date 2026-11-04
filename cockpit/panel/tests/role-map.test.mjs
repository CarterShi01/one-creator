import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import test from "node:test";

import { loadRoleMap, resetRoleMapCacheForTests } from "../dist/panel/src/role-map.js";

function compareCodePoints(left, right) {
  const leftPoints = Array.from(left, (value) => value.codePointAt(0));
  const rightPoints = Array.from(right, (value) => value.codePointAt(0));
  for (let index = 0; index < Math.min(leftPoints.length, rightPoints.length); index += 1) {
    const difference = leftPoints[index] - rightPoints[index];
    if (difference !== 0) return difference;
  }
  return leftPoints.length - rightPoints.length;
}

function stable(value) {
  if (Array.isArray(value)) return value.map(stable);
  if (value != null && typeof value === "object") return Object.fromEntries(Object.entries(value).sort(([left], [right]) => compareCodePoints(left, right)).map(([key, item]) => [key, stable(item)]));
  return value;
}

function digest(value) {
  return `sha256:${createHash("sha256").update(JSON.stringify(stable(value)), "utf8").digest("hex")}`;
}

function withRoleMap(value, run) {
  const directory = mkdtempSync(join(tmpdir(), "oc-role-map-test-"));
  const path = join(directory, "role-map.json");
  writeFileSync(path, JSON.stringify(value), "utf8");
  const previous = process.env.OC_ROLE_MAP_PATH;
  process.env.OC_ROLE_MAP_PATH = path;
  resetRoleMapCacheForTests();
  try { run(); } finally {
    if (previous === undefined) delete process.env.OC_ROLE_MAP_PATH;
    else process.env.OC_ROLE_MAP_PATH = previous;
    resetRoleMapCacheForTests();
    rmSync(directory, { recursive: true, force: true });
  }
}

function generated() {
  return JSON.parse(readFileSync(resolve("resources", "role-map", "current.v2.json"), "utf8"));
}

function reseal(value, surfaceIndex = null) {
  if (surfaceIndex !== null) {
    const catalog = value.surfaces[surfaceIndex].catalog;
    const { content_digest: _inner, ...catalogBody } = catalog;
    catalog.content_digest = digest(catalogBody);
  }
  const { content_digest: _outer, ...body } = value;
  value.content_digest = digest(body);
}


test("canonical digest orders object keys by Unicode code point", () => {
  const corpus = JSON.parse(readFileSync(resolve(
    "../../vendor/contexture/spec/node-catalog/canonicalization-vectors.json",
  ), "utf8"));
  for (const vector of corpus.vectors) {
    assert.equal(digest(vector.value), vector.content_digest, vector.name);
  }
});


test("generated Role Map digest is portable across Python and Node", () => {
  const roleMap = loadRoleMap();
  assert.equal(roleMap.schema, "oc.mcp-role-map/2");
  assert.equal(roleMap.surfaces.length, 2);
  assert.match(roleMap.content_digest, /^sha256:[0-9a-f]{64}$/);
  for (const surface of roleMap.surfaces) {
    assert.equal(surface.catalog.schema, "contexture.node-catalog/v1");
    assert.equal(surface.catalog.application.detail, "definition");
    assert.match(surface.catalog.content_digest, /^sha256:[0-9a-f]{64}$/);
  }
});

test("configured Role Map fails closed on an outer digest mismatch", () => {
  const value = generated();
  value.surfaces[0].label = "tampered";
  withRoleMap(value, () => assert.throws(() => loadRoleMap(), /outer digest mismatch/));
});

test("configured Role Map identifies the surface with an inner digest mismatch", () => {
  const value = generated();
  value.surfaces[1].catalog.nodes[0].description = "tampered";
  const { content_digest: _old, ...body } = value;
  value.content_digest = digest(body);
  withRoleMap(value, () => assert.throws(() => loadRoleMap(), /surface architecture inner digest mismatch/));
});

test("a re-signed but semantically invalid catalog fails closed", () => {
  const value = generated();
  value.surfaces[0].catalog.counts.role += 1;
  reseal(value, 0);
  withRoleMap(value, () => assert.throws(() => loadRoleMap(), /runtime role count mismatch/));
});

test("the OC envelope requires exactly one runtime and one architecture surface", () => {
  const value = generated();
  value.surfaces[1] = structuredClone(value.surfaces[0]);
  reseal(value);
  withRoleMap(value, () => assert.throws(() => loadRoleMap(), /duplicate surface runtime/));
});

test("an explicit missing Role Map path does not fall through to a bundled artifact", () => {
  const previous = process.env.OC_ROLE_MAP_PATH;
  process.env.OC_ROLE_MAP_PATH = "/definitely/missing/oc-role-map.json";
  resetRoleMapCacheForTests();
  try { assert.throws(() => loadRoleMap(), /MCP Role map unavailable/); } finally {
    if (previous === undefined) delete process.env.OC_ROLE_MAP_PATH;
    else process.env.OC_ROLE_MAP_PATH = previous;
    resetRoleMapCacheForTests();
  }
});
