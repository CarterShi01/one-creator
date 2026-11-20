"use strict";

// A difference between Windows and macOS is written down when it is made.
// See the "about" text of platform-ledger.json for how to update it.

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const client = path.join(__dirname, "..", "..");
const ledger = require("./platform-ledger.json");

function sources(directory, extensions) {
  const found = [];
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const target = path.join(directory, entry.name);
    if (entry.isDirectory()) { if (entry.name !== "node_modules") found.push(...sources(target, extensions)); }
    else if (extensions.includes(path.extname(entry.name)) && !/\.test\.tsx?$/.test(entry.name)) found.push(target);
  }
  return found;
}

const count = (text, word) => text.split(word).length - 1;
const relative = (file) => path.relative(client, file).split(path.sep).join("/");

test("every Windows-only or macOS-only branch of the client is in the ledger, with what the other system does", () => {
  const scanned = [
    path.join(client, "host", "main.cjs"), path.join(client, "host", "preload.cjs"),
    ...sources(path.join(client, "host", "lib"), [".cjs"]),
    ...sources(path.join(client, "src"), [".ts", ".tsx", ".css"]),
    ...sources(path.join(client, "..", "workspace", "src"), [".ts", ".tsx", ".css"]),
  ];
  const actual = {};
  for (const file of scanned) {
    const text = fs.readFileSync(file, "utf8");
    const found = { win32: count(text, "win32"), darwin: count(text, "darwin") };
    if (found.win32 || found.darwin) actual[relative(file)] = found;
  }
  const how = "Update frontend/client/host/tests/platform-ledger.json: set the counts and say what the other system does there (or add a line to 'deferred').";
  for (const [file, found] of Object.entries(actual)) {
    const entry = ledger.files[file];
    assert(entry, `${file} now treats a system specially (win32 ×${found.win32}, darwin ×${found.darwin}) and is not in the ledger. ${how}`);
    assert.deepEqual({ win32: entry.win32, darwin: entry.darwin }, found,
      `${file}: its platform-specific code changed. ${how}`);
    assert(typeof entry.other === "string" && entry.other.length >= 20, `${file}: the ledger must say what the other system does.`);
  }
  for (const file of Object.keys(ledger.files)) {
    assert(actual[file], `${file} is in the ledger but no longer treats any system specially; remove its entry.`);
  }
});

test("every script that exists for one system only says what the other system has", () => {
  const scripts = path.join(client, "host", "scripts");
  const oneSystem = fs.readdirSync(scripts).filter((name) => /^(windows-|mac-)|-mac\.cjs$|^local-update$/.test(name))
    .map((name) => `host/scripts/${name}`);
  oneSystem.push("host/installer/lifecycle.nsh");
  assert.deepEqual(Object.keys(ledger.scripts).sort(), oneSystem.sort(),
    "a one-system script was added or removed: record it in the ledger's 'scripts'");
  for (const [file, other] of Object.entries(ledger.scripts)) {
    assert(fs.existsSync(path.join(client, file)), `${file} is in the ledger but does not exist`);
    assert(other === "deferred" || other.length >= 20, `${file}: say what the other system has, or "deferred"`);
  }
  const deferredScripts = Object.values(ledger.scripts).filter((other) => other === "deferred").length;
  assert(deferredScripts === 0 || ledger.deferred.length > 0, "a deferred script needs a line in 'deferred' saying what is missing");
  assert(ledger.deferred.every((line) => typeof line === "string" && line.length >= 20));
});
