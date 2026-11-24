import assert from "node:assert/strict";
import test from "node:test";
import {
  APPEARANCE_STORAGE_KEY, chooseTheme, DEFAULT_APPEARANCE, parseAppearance, readAppearance, resolveTheme, THEMES, writeAppearance,
} from "../../src/design/appearance.ts";

test("the default is paper, following the system with ink at night", () => {
  assert.deepEqual(DEFAULT_APPEARANCE, { followSystem: true, theme: "paper", light: "paper", dark: "ink" });
  assert.equal(resolveTheme(DEFAULT_APPEARANCE, false), "paper");
  assert.equal(resolveTheme(DEFAULT_APPEARANCE, true), "ink");
  assert.deepEqual(THEMES.map((theme) => theme.id), ["paper", "cool", "ink", "abyss"]);
});

test("unreadable storage falls back to the default, field by field", () => {
  for (const raw of [null, "", "not json", "42", "[]", "null"]) assert.deepEqual(parseAppearance(raw), DEFAULT_APPEARANCE);
  assert.deepEqual(parseAppearance(JSON.stringify({ followSystem: "yes", theme: "neon", light: "ink", dark: "paper" })), DEFAULT_APPEARANCE);
  assert.deepEqual(parseAppearance(JSON.stringify({ followSystem: false, theme: "abyss", light: "cool", dark: "abyss" })),
    { followSystem: false, theme: "abyss", light: "cool", dark: "abyss" });
});

test("a fixed palette ignores the system; following the system picks light or dark", () => {
  const fixed = { followSystem: false, theme: "cool", light: "paper", dark: "abyss" };
  assert.equal(resolveTheme(fixed, true), "cool");
  assert.equal(resolveTheme(fixed, false), "cool");
  const follow = { ...fixed, followSystem: true };
  assert.equal(resolveTheme(follow, false), "paper");
  assert.equal(resolveTheme(follow, true), "abyss");
});

test("choosing a card while following the system replaces the choice of its own kind", () => {
  assert.deepEqual(chooseTheme(DEFAULT_APPEARANCE, "cool"), { ...DEFAULT_APPEARANCE, light: "cool" });
  assert.deepEqual(chooseTheme(DEFAULT_APPEARANCE, "abyss"), { ...DEFAULT_APPEARANCE, dark: "abyss" });
  const fixed = { ...DEFAULT_APPEARANCE, followSystem: false };
  assert.deepEqual(chooseTheme(fixed, "ink"), { ...fixed, theme: "ink" });
});

test("writing stores the setting and puts the palette on the document", () => {
  const store = new Map();
  const element = { dataset: {} };
  globalThis.window = {
    localStorage: { getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value) },
    matchMedia: () => ({ matches: false }),
  };
  globalThis.document = { documentElement: element };
  try {
    writeAppearance({ followSystem: false, theme: "abyss", light: "paper", dark: "ink" });
    assert.equal(element.dataset.ocTheme, "abyss");
    assert.equal(JSON.parse(store.get(APPEARANCE_STORAGE_KEY)).theme, "abyss");
    assert.equal(readAppearance().theme, "abyss");
  } finally {
    delete globalThis.window;
    delete globalThis.document;
  }
});
