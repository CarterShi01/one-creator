"use strict";

// The native journeys (lifecycle-tests, ui-tests) drive the application through
// window.oc. They run only on real Windows and macOS machines, so a bridge
// function that was renamed can stay broken in them for a long time. This keeps
// every call they make to one the preload really exposes.

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");

function exposed() {
  const source = fs.readFileSync(path.join(root, "preload.cjs"), "utf8");
  const paths = new Set();
  let group = null;
  for (const line of source.split("\n")) {
    const opened = /^  (\w+): Object\.freeze\(\{$/.exec(line);
    const member = /^    (\w+):/.exec(line);
    const direct = /^  (\w+):/.exec(line);
    if (opened) { group = opened[1]; continue; }
    if (/^  \}\),$/.test(line)) { group = null; continue; }
    if (group && member) paths.add(`${group}.${member[1]}`);
    else if (!group && direct) paths.add(direct[1]);
  }
  return paths;
}

test("native journeys call only what the preload exposes", () => {
  const bridge = exposed();
  assert(bridge.has("server.invoke") && bridge.has("platform") && bridge.has("updates.check"), "the preload was not read correctly");
  const used = [];
  for (const directory of ["lifecycle-tests", "ui-tests"]) {
    for (const name of fs.readdirSync(path.join(root, directory)).filter((file) => file.endsWith(".cjs"))) {
      const source = fs.readFileSync(path.join(root, directory, name), "utf8");
      for (const match of source.matchAll(/window\.oc\.([A-Za-z]+(?:\.[A-Za-z]+)?)\(/g)) used.push([`${directory}/${name}`, match[1]]);
    }
  }
  assert(used.length > 0);
  for (const [file, call] of used) assert(bridge.has(call), `${file} calls window.oc.${call}, which the preload does not expose`);
});
