import assert from "node:assert/strict";
import test from "node:test";

import { planRibbon } from "../../src/query/views/ribbon-layout.ts";

const item = (ref, kind, prominent, small = 80) => ({ ref, kind, prominent, big: 64, small, icon: 28 });
// The Project object's ribbon: New, Use, Organize (seven operations), Review.
const measure = {
  scope: { full: 152, slim: 112 },
  view: { full: 160, collapsed: 72 },
  collapsedGroup: 70, groupChrome: 17, gap: 2,
  groups: [
    { key: "new", caption: 40, items: [item("save", "agent", true), item("create-sub", "agent", false, 96), item("new-page", "direct", false), item("upload", "direct", false, 56)] },
    { key: "use", caption: 40, items: [item("use", "agent", true), item("plan", "agent", true)] },
    { key: "organize", caption: 70, items: [item("organize", "agent", true), item("merge", "agent", false), item("distill", "agent", false),
      item("edit", "direct", false), item("move", "direct", false), item("trash", "direct", false), item("pause", "direct", false), item("archive", "direct", false)] },
    { key: "review", caption: 50, items: [item("history", "direct", false)] },
  ],
};
const group = (plan, key) => plan.groups.find((value) => value.key === key);

test("a wide window shows every action, large ones as their own column, small ones three to a column", () => {
  const plan = planRibbon(measure, 2000);
  assert.equal(plan.fits, true);
  assert.equal(plan.slim, false);
  assert.equal(plan.viewCollapsed, false);
  assert.deepEqual(group(plan, "new").columns, [{ kind: "big", ref: "save" }, { kind: "small", refs: ["create-sub", "new-page", "upload"] }]);
  assert.deepEqual(group(plan, "organize").columns.map((column) => column.kind === "big" ? column.ref : column.refs),
    ["organize", ["merge", "distill", "edit"], ["move", "trash", "pause"], ["archive"]]);
  assert.ok(plan.groups.every((value) => value.folded.length === 0 && !value.collapsed));
  // New: 64 + 96 (widest small) + one gap + chrome.
  assert.equal(group(plan, "new").width, 64 + 96 + 2 + 17);
});

test("narrowing gives way in the spec's order and never drops a group's first column", () => {
  const full = planRibbon(measure, 2000).width;
  const step1 = planRibbon(measure, full - 1);
  assert.equal(step1.slim && step1.viewCollapsed, true);
  assert.ok(step1.groups.every((value) => value.folded.length === 0));

  // Folding starts with the rightmost group that can give anything: Organize's last operations.
  const step2 = planRibbon(measure, step1.width - 60);
  assert.equal(step2.fits, true);
  assert.deepEqual(group(step2, "organize").folded, ["archive"]);
  assert.equal(group(step2, "new").folded.length, 0);

  const tight = planRibbon(measure, 560);
  assert.equal(tight.fits, true);
  for (const value of tight.groups) {
    if (value.collapsed) continue;
    assert.ok(value.columns.length >= 1, value.key);
  }
  // Organize keeps 整理, its first column, even when everything else of it is folded.
  if (!group(tight, "organize").collapsed) assert.equal(group(tight, "organize").columns[0].ref ?? group(tight, "organize").columns[0].refs[0], "organize");

  // Very narrow: Review and Organize collapse before Use and New.
  const narrow = planRibbon(measure, 420);
  assert.equal(group(narrow, "review").collapsed, true);
  assert.equal(group(narrow, "organize").collapsed, true);
  const narrowest = planRibbon(measure, 300);
  assert.equal(narrowest.groups.every((value) => value.collapsed), true);
  assert.equal(narrowest.agentIcons, true);
});

test("folded actions come back as soon as they fit again, left groups first", () => {
  const full = planRibbon(measure, 2000).width;
  for (let width = full; width > 260; width -= 7) {
    const plan = planRibbon(measure, width);
    // Monotone: a wider ribbon never hides more than a narrower one.
    const wider = planRibbon(measure, width + 7);
    const hidden = (value) => value.groups.reduce((sum, item) => sum + (item.collapsed ? 100 : item.folded.length), 0);
    assert.ok(hidden(wider) <= hidden(plan), `width ${width}`);
    if (plan.fits) assert.ok(plan.width <= width + 0.5, `width ${width}`);
  }
});

test("a group of only large actions and an empty ribbon are planned too", () => {
  const only = { ...measure, groups: [{ key: "new", caption: 40, items: [item("connect", "direct", true)] }] };
  assert.deepEqual(planRibbon(only, 1200).groups[0].columns, [{ kind: "big", ref: "connect" }]);
  const empty = { ...measure, groups: [] };
  assert.equal(planRibbon(empty, 400).fits, true);
});
