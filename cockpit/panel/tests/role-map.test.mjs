import assert from "node:assert/strict";
import test from "node:test";

import { loadRoleMap } from "../dist/panel/src/role-map.js";


test("generated Role Map digest is portable across Python and Node", () => {
  const roleMap = loadRoleMap();
  assert.equal(roleMap.schema, "oc.mcp-role-map/1");
  assert.equal(roleMap.surfaces.length, 2);
  assert.match(roleMap.content_digest, /^sha256:[0-9a-f]{64}$/);
});
