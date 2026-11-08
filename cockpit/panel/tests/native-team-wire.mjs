import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { readTeamTreeSnapshot } from "../dist/panel/src/team-tree.js";

const directory = process.argv[2];
assert.ok(directory, "Parent native wire evidence directory is mandatory");
const reads = [];
for (const name of ["before", "retained", "after"]) {
  const wire = JSON.parse(await readFile(resolve(directory, `${name}.json`), "utf8"));
  const snapshot = await readTeamTreeSnapshot(
    () => { throw new Error("Managed BFF must not read static artifacts"); },
    async (path) => { assert.equal(path, "/v1/team/tree"); return wire; }, "actor",
  );
  assert.equal(snapshot.roster[0].graph_version.generation_uuid, snapshot.view.generation_uuid);
  assert.equal(snapshot.identities[0].node_id, "team-id");
  reads.push(snapshot);
}
assert.equal(reads[0].view.generation_uuid, reads[1].view.generation_uuid);
assert.notEqual(reads[0].view.generation_uuid, reads[2].view.generation_uuid);
assert.equal(reads[2].catalog.nodes[1].name, "renamed");
assert.deepEqual(reads[2].roster[0].graph_version.skill_node_ids, ["extra-id", "skill-id"]);
console.log("Actual native HTTP -> BFF whitelist/digest -> shared contract: 3 accepted wires verified");
