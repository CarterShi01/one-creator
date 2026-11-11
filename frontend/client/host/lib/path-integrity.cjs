"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

function assertUnlinkedPath(value, message) {
  const resolved = path.resolve(value);
  const root = path.parse(resolved).root;
  let cursor = root;
  for (const component of resolved.slice(root.length).split(path.sep).filter(Boolean)) {
    cursor = path.join(cursor, component);
    assert(!fs.lstatSync(cursor).isSymbolicLink(), message);
  }
  return resolved;
}

module.exports = { assertUnlinkedPath };
