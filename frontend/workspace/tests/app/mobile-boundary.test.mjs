import assert from "node:assert/strict";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { mobileDependencyViolations } from "../../scripts/check-architecture.mjs";

const root = fileURLToPath(new URL("../../", import.meta.url));
const file = (path) => resolve(root, path);

test("mobile boundary follows alias, barrel and relative transitive imports instead of only scanning surface names", () => {
  for (const source of ['"@/surfaces/agent/provider"', '"../../../workspace/src/surfaces/agent/provider"']) {
    const graph = new Map([
      [file("../web/src/mobile-next/Entry.tsx"), `import { View } from ${source};`],
      [file("src/surfaces/agent/provider.tsx"), "export const View = null;"],
    ]);
    assert.equal(mobileDependencyViolations(graph).length, 1, source);
  }
  const transitive = new Map([
    [file("../web/src/mobile-next/Entry.tsx"), 'import { read } from "@/query";'],
    [file("src/query/index.ts"), 'export { read } from "./reader";'],
    [file("src/query/reader.ts"), 'import { View } from "../floorplans";'],
    [file("src/floorplans/index.ts"), "export const View = null;"],
  ]);
  assert.match(mobileDependencyViolations(transitive)[0], /query\/reader.*floorplans/);
  transitive.set(file("src/query/reader.ts"), 'export { read } from "./legacy.mjs";');
  transitive.set(file("src/query/legacy.mjs"), 'export { View } from "../surfaces/agent/provider";');
  transitive.set(file("src/surfaces/agent/provider.tsx"), "export const View = null;");
  assert.match(mobileDependencyViolations(transitive)[0], /legacy\.mjs.*surfaces/);
  transitive.set(file("src/query/legacy.mjs"), "export const read = () => import(selectedModule);");
  assert.match(mobileDependencyViolations(transitive)[0], /computed module import/);
});

test("mobile can share domain queries, state, platform ports and the standalone brand geometry but not UI barrels", () => {
  const graph = new Map([
    [file("../web/src/mobile-next/Entry.tsx"), 'import { read } from "@/query"; import { BrandMark } from "@/ui/primitives/BrandMark";'],
    [file("src/query/index.ts"), 'export { read } from "./reader";'],
    [file("src/query/reader.ts"), 'import { context } from "../platform/request-context";'],
    [file("src/platform/request-context.ts"), "export const context = null;"],
    [file("src/ui/primitives/BrandMark.tsx"), "export const BrandMark = null;"],
  ]);
  assert.deepEqual(mobileDependencyViolations(graph), []);
  graph.set(file("../web/src/mobile-next/Entry.tsx"), 'import { BrandMark } from "@/ui/primitives";');
  graph.set(file("src/ui/primitives/index.ts"), 'export { BrandMark } from "./BrandMark";');
  assert.equal(mobileDependencyViolations(graph).length, 1);
});
