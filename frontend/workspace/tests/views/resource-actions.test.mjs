import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import {
  actionCommandDetail, actionCommandId, actionIcon, emptyStateAction, ribbonActions, ribbonGroups, ribbonSentence,
} from "../../src/query/views/resource-actions.ts";

const agent = (ref, target, group, order, extra = {}) => {
  const [module, name] = ref.split("/");
  return { ref, module, name, title: extra.title ?? name, target, kind: "agent", group, order, hint: "说明", command: "",
    sentence: extra.sentence ?? `请用 OC 的 ${ref} 处理${target ? "「{target}」" : ""}。` };
};
const direct = (command, target, group, order, title = command) => {
  const [module, name] = command.split(".");
  return { ref: `${module}/${name}`, module, name, title, target, kind: "direct", group, order, hint: "", command, sentence: "" };
};

const catalog = [
  agent("project/create", "", "new", 10, { title: "新建项目" }),
  agent("project/save", "project", "new", 10, { title: "记下对话" }),
  agent("project/distill", "project", "organize", 30, { title: "提炼" }),
  agent("project/organize", "project", "organize", 10, { title: "整理" }),
  agent("project/merge", "project", "organize", 20, { title: "合并" }),
  direct("project.new-page", "project", "new", 20, "新建一页"),
  direct("project.archive", "project", "organize", 70, "归档"),
  direct("project.history", "project", "review", 10, "历史"),
  agent("work/plan", "", "new", 10, { title: "规划" }),
  agent("work/explain", "task", "use", 10, { title: "讲讲结果" }),
];
const known = new Set(["project.new-page", "project.history"]);
const knows = (command) => known.has(command);
const project = { kind: "project", id: "site", title: "官网改版" };

test("nothing selected shows the collection's actions; a selection shows that object's", () => {
  assert.deepEqual(ribbonActions(catalog, "project", undefined, knows).map((a) => a.ref), ["project/create"]);
  assert.deepEqual(ribbonActions(catalog, "project", project, knows).map((a) => a.ref),
    ["project/save", "project/distill", "project/organize", "project/merge", "project/new-page", "project/history"]);
  assert.deepEqual(ribbonActions(catalog, "work", { kind: "task", id: "7" }, knows).map((a) => a.ref), ["work/explain"]);
  assert.deepEqual(ribbonActions(catalog, "agent", undefined, knows), []);
});

test("a direct action without a handler, or an Agent action without a sentence, is absent (never greyed)", () => {
  const refs = ribbonActions(catalog, "project", project, knows).map((a) => a.ref);
  assert.equal(refs.includes("project/archive"), false);
  const silent = [{ ...catalog[1], sentence: "" }];
  assert.deepEqual(ribbonActions(silent, "project", project, () => true), []);
  assert.deepEqual(ribbonActions(catalog, "project", project, () => false).every((a) => a.kind === "agent"), true);
});

test("blocks come in New / Use / Organize / Review order, sorted by order, and empty blocks disappear", () => {
  const groups = ribbonGroups(ribbonActions(catalog, "project", project, knows));
  assert.deepEqual(groups.map((g) => g.label), ["New", "Organize", "Review"]);
  assert.deepEqual(groups[0].actions.map((a) => a.title), ["记下对话", "新建一页"]);
  assert.deepEqual(groups[1].actions.map((a) => a.title), ["整理", "合并", "提炼"]);
  assert.deepEqual(ribbonGroups([]).length, 0);
  assert.deepEqual(ribbonGroups([], { review: true }).map((g) => g.group), ["review"]);
});

test("rows from an older server read as Agent / Use / order 0", () => {
  const old = { ref: "team/consult", module: "team", name: "consult", title: "问问团队", target: "", sentence: "请用 OC 的 team/consult。" };
  const groups = ribbonGroups(ribbonActions([old], "team", undefined, knows));
  assert.deepEqual(groups.map((g) => g.group), ["use"]);
  assert.equal(actionCommandDetail(old), "复制给 Agent");
});

test("the copied sentence substitutes the selection; direct actions copy nothing", () => {
  assert.equal(ribbonSentence(catalog[1], project), "请用 OC 的 project/save 处理「官网改版（site）」。");
  assert.equal(ribbonSentence(catalog[0]), "请用 OC 的 project/create 处理。");
  assert.equal(ribbonSentence(catalog[5], project), "");
  assert.throws(() => ribbonSentence(catalog[1]));
});

test("the empty state offers the earliest Agent action", () => {
  assert.equal(emptyStateAction(ribbonActions(catalog, "project", project, knows)).ref, "project/save");
  assert.equal(emptyStateAction([catalog[5]]), undefined);
});

test("palette ids stay inside the command grammar and are unique per action", () => {
  const ids = catalog.map(actionCommandId);
  assert.equal(new Set(ids).size, ids.length);
  for (const id of ids) assert.match(id, /^[a-z][a-z0-9._/-]{0,127}$/);
  assert.equal(actionCommandId(catalog[5]), "action.project.new-page");
  assert.equal(actionCommandDetail(catalog[5]), "直接执行");
  assert.equal(actionIcon(catalog[0]), "folder-plus");
  assert.equal(actionIcon({ ...catalog[0], ref: "x/unknown", command: "" }), "dot");
});

test("every action of the served catalog has its own ribbon icon", () => {
  // The ui-contract fixture is `ActionCatalog().list_actions(kind="all")` from the server.
  const served = JSON.parse(readFileSync(new URL("../../../web/ui-contract/action-catalog.fixture.json", import.meta.url), "utf8"));
  const rows = Array.isArray(served) ? served : served.actions;
  assert.ok(rows.length > 40);
  const missing = rows.filter((row) => actionIcon(row) === "dot").map((row) => row.command || row.ref);
  assert.deepEqual(missing, []);
});
