import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import {
  actionAvailability, actionCommandDetail, actionCommandId, actionIcon, actionVariants, availableActions, emptyStateAction,
  ribbonActions, ribbonGroups, ribbonSentence, sentenceParts,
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
  // Dangerous operations close their group, whatever their order (spec 9.9).
  const risky = ribbonGroups([{ ...catalog[6], danger: true, order: 1 }, catalog[3], catalog[4]]);
  assert.deepEqual(risky[0].actions.map((a) => a.title), ["整理", "合并", "归档"]);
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
  const batch = agent("agent/archive-selected-sessions", "agent", "organize", 20, {
    sentence: "请归档这些 Session：\n{selection}\nAgent：{target}。",
  });
  assert.equal(ribbonSentence(batch, { kind: "agent", id: "a1", title: "Codex" }, undefined, { selection: "- rrun_1｜发布复盘" }),
    "请归档这些 Session：\n- rrun_1｜发布复盘\nAgent：Codex（a1）。");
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
  // An unknown action falls back to its group's icon, a groupless one to a dot.
  assert.equal(actionIcon({ ...catalog[0], ref: "x/unknown", command: "" }), "plus");
  assert.equal(actionIcon({ ...catalog[0], ref: "x/unknown", command: "", group: undefined }), "dot");
  // The catalog's own icon wins when this client draws it.
  assert.equal(actionIcon({ ...catalog[0], icon: "lightbulb" }), "lightbulb");
  assert.equal(actionIcon({ ...catalog[0], icon: "not-an-icon" }), "folder-plus");
});

test("every action of the served catalog has its own ribbon icon", () => {
  // The ui-contract fixture is `ActionCatalog().list_actions(kind="all")` from the server.
  const served = JSON.parse(readFileSync(new URL("../../../web/ui-contract/action-catalog.fixture.json", import.meta.url), "utf8"));
  const rows = Array.isArray(served) ? served : served.actions;
  assert.ok(rows.length > 40);
  const missing = rows.filter((row) => actionIcon(row) === "dot").map((row) => row.command || row.ref);
  assert.deepEqual(missing, []);
});

test("availability: what does not apply is hidden, what cannot run yet is disabled with its reason", () => {
  const pause = { ...direct("project.pause", "project", "organize", 64, "暂停"), requires: ["project.active"] };
  const resume = { ...direct("project.resume", "project", "organize", 66, "继续"), requires: ["project.paused"] };
  const edit = { ...direct("project.edit", "project", "organize", 40, "编辑"), requires: ["project.page-selected"] };
  const plain = catalog[3];
  const active = new Set(["project.active"]);
  assert.deepEqual(actionAvailability(pause, active), { state: "enabled" });
  assert.deepEqual(actionAvailability(resume, active), { state: "hidden" });
  assert.equal(actionAvailability(edit, active).state, "disabled");
  assert.match(actionAvailability(edit, active).reason, /先在左侧/);
  assert.deepEqual(actionAvailability(edit, new Set(["project.page-selected"])), { state: "enabled" });
  // While the object is read, conditioned buttons wait hidden instead of flashing the wrong one.
  assert.deepEqual(actionAvailability(pause, undefined), { state: "hidden" });
  assert.deepEqual(actionAvailability(plain, undefined), { state: "enabled" });
  // A condition this client does not know holds; the server decides.
  assert.deepEqual(actionAvailability({ ...plain, requires: ["project.newer-fact"] }, new Set()), { state: "enabled" });
  // Agent procedures use the same prerequisite language and disabled state as direct operations.
  assert.deepEqual(actionAvailability({ ...plain, requires: ["project.page-selected"] }, new Set()),
    { state: "disabled", reason: "先在左侧打开「笔记」或「资料」下的一页。" });
  assert.deepEqual(availableActions([pause, resume, edit, plain], active).map(({ action, availability }) => [action.title, availability.state]),
    [["暂停", "enabled"], ["编辑", "disabled"], ["整理", "enabled"]]);
});

test("variants: the first is the default, each copies its own sentence with the selection", () => {
  const organize = { ...catalog[3], variants: [
    { name: "all", title: "全面整理", hint: "都看", sentence: catalog[3].sentence },
    { name: "time", title: "按时间", hint: "过期的归档", sentence: "请用 OC 的 project/organize 按时间整理「{target}」。" },
  ] };
  assert.deepEqual(actionVariants(organize).map((v) => v.name), ["all", "time"]);
  assert.equal(ribbonSentence(organize, project), ribbonSentence(organize, project, "all"));
  assert.equal(ribbonSentence(organize, project, "time"), "请用 OC 的 project/organize 按时间整理「官网改版（site）」。");
  // An unknown variant copies the default; a single or malformed list is no choice at all.
  assert.equal(ribbonSentence(organize, project, "gone"), ribbonSentence(organize, project));
  assert.deepEqual(actionVariants({ ...organize, variants: [organize.variants[0]] }), []);
  assert.deepEqual(actionVariants({ ...organize, variants: "x" }), []);
  assert.deepEqual(actionVariants({ ...catalog[5], variants: organize.variants }), []);
});

test("a sentence's blanks are marked for the person to fill in", () => {
  assert.deepEqual(sentenceParts("整理会话。项目：＿，时间：＿。"), [
    { text: "整理会话。项目：", blank: false }, { text: "＿", blank: true }, { text: "，时间：", blank: false },
    { text: "＿", blank: true }, { text: "。", blank: false }]);
  assert.deepEqual(sentenceParts("没有空"), [{ text: "没有空", blank: false }]);
});

test("parameterized Agent actions preview blanks and copy complete values", () => {
  const scan = agent("agent/organize-sessions", "agent", "organize", 10, {
    sentence: "请扫描 {target} 会话。项目：{project}，时间：{period}。",
  });
  const selected = { kind: "agent", id: "agent_1", title: "Codex" };
  assert.equal(ribbonSentence(scan, selected), "请扫描 Codex（agent_1） 会话。项目：＿，时间：＿。");
  assert.equal(ribbonSentence(scan, selected, undefined, { project: "oc", period: "最近 30 天" }),
    "请扫描 Codex（agent_1） 会话。项目：oc，时间：最近 30 天。");
});
