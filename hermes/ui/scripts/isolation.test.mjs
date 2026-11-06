import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { verifyArchives } from "./archive-integrity.mjs";

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
test("native facade transport is private and independent", () => {
  assert.match(read("main.tsx"), /streamNativeEvents/);
  assert.doesNotMatch(read("main.tsx"), /@\/|@oc\/|ChatSurface|notebookAssistant|speech|context_ref/);
  assert.match(read("transport.ts"), /\/api\/assistant\//);
  assert.doesNotMatch(read("vite.config.ts"), /cockpit|mock-hermes/);
  assert.match(read("vite.config.ts"), /outside its own root denied/);
  const pkg = JSON.parse(read("package.json"));
  assert.deepEqual(Object.keys(pkg.dependencies).sort(), ["react", "react-dom"]);
  assert.doesNotMatch(JSON.stringify(pkg), /file:|workspace:|@one-creator/);
});

test("retired UI is text provenance, never a runtime exception", () => {
  verifyArchives();
});

test("live source imports are local or declared packages", () => {
  for (const file of ["main.tsx", "transport.ts"]) {
    for (const match of read(file).matchAll(/(?:from\s*|import\s*)["']([^"']+)["']/g)) {
      assert.match(match[1], /^(?:\.\/|react(?:-dom)?(?:\/|$))/);
    }
  }
  const lock = JSON.parse(read("package-lock.json"));
  assert.equal(lock.name, "@hermes/mock-ui");
  assert.doesNotMatch(JSON.stringify(lock), /file:|workspace:|@one-creator|cockpit/);
});