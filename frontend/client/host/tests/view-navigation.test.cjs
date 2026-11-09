"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { navigationState, navigateView } = require("../lib/view-navigation.cjs");
test("native history controls cannot supply URLs or perform unavailable actions", () => {
  const calls = [];
  const contents = { isDestroyed: () => false, reload: () => calls.push("reload"),
    navigationHistory: { canGoBack: () => true, canGoForward: () => false,
      goBack: () => calls.push("back"), goForward: () => calls.push("forward") } };
  assert.deepEqual(navigationState(contents), { back: true, forward: false, reload: true });
  navigateView(contents, "back");
  navigateView(contents, "reload");
  assert.deepEqual(calls, ["back", "reload"]);
  for (const action of ["forward", "https://other.example", "execute", null]) assert.throws(() => navigateView(contents, action));
  assert.throws(() => navigateView(null, "reload"));
  assert.deepEqual(navigationState({ isDestroyed: () => true }), { back: false, forward: false, reload: false });
});
