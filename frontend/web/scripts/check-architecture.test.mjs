import assert from "node:assert/strict";
import test from "node:test";
import { architectureViolations } from "./check-architecture.mjs";

test("Cockpit Next source respects the architecture boundary", async () => {
  assert.deepEqual(await architectureViolations(), []);
});
