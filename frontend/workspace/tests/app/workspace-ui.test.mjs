import assert from "node:assert/strict";
import test from "node:test";
import { createWorkspaceUiStore } from "../../src/state/workspace-ui/workspace-ui.store.ts";
import { changeRequestContext } from "../../src/platform/request-context.ts";
import { clearPrivateViewStorage } from "../../src/state/persistence/storage.ts";

test("view state survives reload but cannot cross server or account namespaces", () => {
  const entries = new Map();
  const prior = globalThis.window;
  globalThis.window = { sessionStorage: {
    getItem: (key) => entries.get(key) ?? null,
    setItem: (key, value) => entries.set(key, value),
    removeItem: (key) => entries.delete(key),
  } };
  try {
    const first = createWorkspaceUiStore({}, "https://one.example:account:alice");
    assert.equal(first.persist.hasHydrated(), true);
    first.getState().setNodeExpanded("project:private", true);
    first.getState().setDetailPaneSize(600);
    const restored = createWorkspaceUiStore({}, "https://one.example:account:alice");
    assert.equal(restored.getState().expandedNodeIds.has("project:private"), true);
    assert.equal(restored.getState().detailPaneSize, 600);
    for (const scope of ["https://two.example:account:alice", "https://one.example:account:bob"]) {
      const other = createWorkspaceUiStore({}, scope);
      assert.equal(other.getState().expandedNodeIds.size, 0);
      assert.equal(other.getState().detailPaneSize, 420);
    }
  } finally { globalThis.window = prior; }
});

test("blocked or corrupt view storage reports a static failure without blocking UI actions", () => {
  const prior = globalThis.window, warning = console.warn;
  const warnings = [];
  console.warn = (...args) => warnings.push(args);
  try {
    globalThis.window = { get sessionStorage() { throw new DOMException("private storage detail", "SecurityError"); } };
    const blocked = createWorkspaceUiStore({}, "blocked");
    blocked.getState().setNodeExpanded("project:one", true);
    blocked.getState().setDetailPaneSize(500);
    assert.equal(blocked.getState().expandedNodeIds.has("project:one"), true);
    assert.equal(blocked.getState().detailPaneSize, 500);
    assert.equal(warnings.length, 1);
    assert.doesNotMatch(JSON.stringify(warnings), /private storage detail/);
    globalThis.window = { sessionStorage: { getItem: () => "{broken" } };
    const corrupt = createWorkspaceUiStore({}, "corrupt");
    assert.equal(corrupt.getState().expandedNodeIds.size, 0);
    assert.equal(warnings.length, 2);
  } finally { globalThis.window = prior; console.warn = warning; }
});

test("identity resets erase private view metadata and an old UI continuation cannot recreate it", () => {
  const entries = new Map(), prior = globalThis.window;
  globalThis.window = { sessionStorage: {
    get length() { return entries.size; }, key: (index) => [...entries.keys()][index] ?? null,
    getItem: (key) => entries.get(key) ?? null, setItem: (key, value) => entries.set(key, value), removeItem: (key) => entries.delete(key),
  } };
  try {
    const old = createWorkspaceUiStore({}, "old");
    old.getState().setNodeExpanded("private-resource", true);
    entries.set("cockpit-next:next:old:recent:v1", '[{"href":"/cockpit","label":"Private"}]');
    entries.set("cockpit-next:next:old:preferences:v1", "theme");
    changeRequestContext("new");
    clearPrivateViewStorage();
    assert.equal(entries.size, 1);
    old.getState().setDetailPaneSize(600);
    assert.equal(entries.size, 1);
    assert.equal(entries.get("cockpit-next:next:old:preferences:v1"), "theme");
    const current = createWorkspaceUiStore({}, "new");
    current.getState().setDetailPaneSize(500);
    assert.equal(entries.size, 2);
  } finally { globalThis.window = prior; }
});

test("a resource's first screen is remembered per OC and account, trimmed and cleaned", () => {
  const entries = new Map();
  const prior = globalThis.window;
  globalThis.window = { sessionStorage: {
    getItem: (key) => entries.get(key) ?? null,
    setItem: (key, value) => entries.set(key, value),
    removeItem: (key) => entries.delete(key),
  } };
  try {
    const first = createWorkspaceUiStore({}, "https://one.example:account:alice");
    first.getState().rememberCollection("project:", { order: ["b", "a"], shown: 48, scrollTop: 640 });
    first.getState().rememberCollection("project:", { focus: "a" });
    first.getState().rememberCollection("work:", { pages: { todo: 3, done: 0, bad: 1.5 } });
    const restored = createWorkspaceUiStore({}, "https://one.example:account:alice");
    assert.deepEqual(restored.getState().collections["project:"], { order: ["b", "a"], shown: 48, scrollTop: 640, focus: "a" });
    assert.deepEqual(restored.getState().collections["work:"], { pages: { todo: 3 } });
    assert.deepEqual(createWorkspaceUiStore({}, "https://two.example:account:alice").getState().collections, {});
    // Entering the module afresh forgets its screens only.
    restored.getState().forgetCollections("project:");
    assert.deepEqual(Object.keys(restored.getState().collections), ["work:"]);
    // Many collections: only the most recent are kept.
    for (let index = 0; index < 40; index += 1) restored.getState().rememberCollection(`team:${index}`, { shown: index + 1 });
    assert.equal(Object.keys(restored.getState().collections).length, 24);
    assert.ok("team:39" in restored.getState().collections && !("team:0" in restored.getState().collections));
    // A state written before collections existed still loads.
    entries.set([...entries.keys()][0], JSON.stringify({ state: { expandedNodeIds: ["x"], detailPaneSize: 500 }, version: 1 }));
    const older = createWorkspaceUiStore({}, "https://one.example:account:alice");
    assert.equal(older.getState().detailPaneSize, 500);
    assert.deepEqual(older.getState().collections, {});
  } finally { globalThis.window = prior; }
});
