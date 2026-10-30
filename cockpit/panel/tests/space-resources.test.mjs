import assert from "node:assert/strict";
import test from "node:test";

import { spaceObjectResources } from "../dist/panel/src/experience/assemble.js";

test("Space object reads stay inside the selected domain", () => {
  assert.deepEqual(spaceObjectResources("project"), ["projects", "team"]);
  assert.deepEqual(spaceObjectResources("infra"), ["infra"]);
  assert.deepEqual(spaceObjectResources("role"), [
    "projects", "team", "team_resources", "team_drafts", "team_ops",
  ]);
  assert.deepEqual(spaceObjectResources("team-resource"), spaceObjectResources("role"));
});
