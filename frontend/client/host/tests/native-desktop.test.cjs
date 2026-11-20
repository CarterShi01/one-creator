"use strict";

const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");
const { accelerator, DEFAULT_SHORTCUT, createGlobalShortcut } = require("../lib/global-shortcut.cjs");
const { createDesktopNotifications } = require("../lib/desktop-notifications.cjs");
const { createDesktopSettings } = require("../lib/desktop-settings.cjs");

test("global shortcut conflicts retain the old binding and quit unregisters only the owned binding", () => {
  const registered = new Map(), blocked = new Set(["Control+Alt+O"]);
  registered.set("Control+Alt+B", () => {});
  const native = {
    register: (key, action) => { if (blocked.has(key)) return false; registered.set(key, action); return true; },
    unregister: (key) => registered.delete(key),
  };
  let resumes = 0, saved = 0;
  const shortcut = createGlobalShortcut({ globalShortcut: native, resume: () => resumes++, log() {} });
  const defaultKey = accelerator(DEFAULT_SHORTCUT);
  assert.equal(shortcut.register().registered, true);
  registered.get(defaultKey)();
  assert.equal(resumes, 1);
  const conflict = shortcut.register("Ctrl+Alt+O", () => saved++);
  assert.match(conflict.error, /占用/);
  assert.equal(conflict.accelerator, defaultKey);
  assert.equal(saved, 0);
  assert.equal(registered.has(defaultKey), true);
  shortcut.register(DEFAULT_SHORTCUT, () => saved++);
  assert.equal(saved, 1);
  const failedSave = shortcut.register("Control+Shift+P", () => { throw new Error("private path"); });
  assert.match(failedSave.error, /没有保存/);
  assert.equal(registered.has("Control+Shift+P"), false);
  assert.equal(registered.has(defaultKey), true);
  shortcut.close();
  assert.deepEqual([...registered.keys()], ["Control+Alt+B"]);
});

test("shortcut input is a closed accelerator, not executable or a silently substituted default", () => {
  assert.equal(accelerator("Ctrl+Shift+Space"), DEFAULT_SHORTCUT.replace("CommandOrControl", "Control"));
  assert.equal(accelerator(DEFAULT_SHORTCUT, "darwin"), "Command+Shift+Space");
  assert.equal(accelerator("Shift+Ctrl+Space"), "Control+Shift+Space");
  for (const value of ["Q", "Ctrl+Q", "Ctrl+Ctrl+Space", "Control+Shift+Space;exec", "https://example.com", null]) {
    assert.throws(() => accelerator(value), TypeError);
  }
});

function notificationFixture() {
  let scope = { epoch: 1, server: "https://one.example", account: "alice", revision: "1" };
  let foreground = false, enabled = true, read;
  const shown = [], reads = [], opened = [], errors = [], logs = [];
  class Notification extends EventEmitter {
    static isSupported() { return true; }
    constructor(options) { super(); this.options = options; }
    show() { shown.push(this); }
    close() { this.emit("close"); }
  }
  const id = `msg_${"a".repeat(24)}`;
  const view = { message: { message_id: id, kind: "action_required", state: "open",
    summary: "PRIVATE-TITLE", instruction: "PRIVATE-BODY" }, effective_disposition: "unread" };
  read = async () => view;
  const owner = createDesktopNotifications({
    Notification, getScope: () => scope, enabled: () => enabled, isForeground: () => foreground,
    readMessage: async (id, current) => { reads.push({ id, current }); return read(); },
    open: (href, current) => opened.push({ href, current }), onError: (message) => errors.push(message),
    log: (type, content) => logs.push({ type, content }),
  });
  return { owner, id, view, shown, reads, opened, errors, logs,
    notice: { type: "change", change: { resource: "message", id }, epoch: 1 },
    scope: (value) => { scope = value; }, foreground: (value) => { foreground = value; },
    enabled: (value) => { enabled = value; }, read: (value) => { read = value; },
  };
}
const settle = () => new Promise((resolve) => setImmediate(resolve));

test("one background Message change reads the authorized owner, deduplicates, hides content and opens the exact message", async () => {
  const fixture = notificationFixture();
  fixture.owner.change(fixture.notice); fixture.owner.change(fixture.notice);
  await settle();
  assert.equal(fixture.reads.length, 1);
  assert.equal(fixture.shown.length, 1);
  assert.doesNotMatch(JSON.stringify({ notifications: fixture.shown.map((value) => value.options), logs: fixture.logs }), /PRIVATE/);
  fixture.shown[0].emit("click");
  await settle();
  assert.equal(fixture.opened[0].href, `/cockpit?v=automation&automation_view=messages&f=all&msg=${fixture.id}`);
  fixture.owner.change(fixture.notice);
  await settle();
  assert.equal(fixture.reads.length, 1);
  fixture.owner.close();
});

test("foreground, disabled notifications, closed or snoozed messages never produce a toast", async () => {
  const fixture = notificationFixture();
  fixture.foreground(true); fixture.owner.change(fixture.notice);
  fixture.foreground(false); fixture.enabled(false); fixture.owner.change(fixture.notice);
  assert.equal(fixture.reads.length, 0);
  fixture.enabled(true);
  fixture.read(async () => ({ ...fixture.view, effective_disposition: "snoozed" }));
  fixture.owner.change(fixture.notice); await settle();
  fixture.read(async () => ({ ...fixture.view, message: { ...fixture.view.message, state: "resolved" } }));
  fixture.owner.change(fixture.notice); await settle();
  assert.equal(fixture.shown.length, 0);
  fixture.owner.close();
});

test("late owner reads and clicks cannot cross a server/account epoch or recreate notifications after quit", async () => {
  const fixture = notificationFixture();
  let finish;
  fixture.read(() => new Promise((resolve) => { finish = resolve; }));
  fixture.owner.change(fixture.notice);
  fixture.scope({ epoch: 2, server: "https://two.example", account: "bob", revision: "1" });
  finish(fixture.view); await settle();
  assert.equal(fixture.shown.length, 0);
  assert.equal(fixture.errors.length, 0);
  fixture.scope({ epoch: 1, server: "https://one.example", account: "alice", revision: "1" });
  fixture.read(async () => fixture.view);
  fixture.owner.change(fixture.notice); await settle();
  fixture.scope(null);
  fixture.shown[0].emit("click"); await settle();
  assert.equal(fixture.opened.length, 0);
  fixture.owner.close();
  fixture.owner.change(fixture.notice); await settle();
  assert.equal(fixture.shown.length, 1);
});

test("failed notification reads report a static error without publishing message contents", async () => {
  const fixture = notificationFixture();
  fixture.read(async () => { throw new Error("PRIVATE-BODY"); });
  fixture.owner.change(fixture.notice); await settle();
  assert.equal(fixture.errors.length, 1);
  assert.doesNotMatch(JSON.stringify({ errors: fixture.errors, logs: fixture.logs }), /PRIVATE/);
  assert.equal(fixture.shown.length, 0);
  fixture.owner.close();
});

test("desktop preferences persist without credentials and corrupt preferences cannot silently re-enable notifications", async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "oc-desktop-settings-"));
  try {
    const file = path.join(directory, "settings.json"), logs = [];
    let settings = await createDesktopSettings({ file, log: (...args) => logs.push(args) });
    settings.save({ notifications: false, shortcut: "Ctrl+Alt+O" });
    settings = await createDesktopSettings({ file, log: (...args) => logs.push(args) });
    assert.equal(settings.state.notifications, false);
    assert.equal(settings.state.shortcut, "Control+Alt+O");
    assert.throws(() => settings.save({ token: "PRIVATE" }), TypeError);
    fs.writeFileSync(file, "{PRIVATE corrupted preferences");
    settings = await createDesktopSettings({ file, log: (...args) => logs.push(args) });
    assert.equal(settings.state.notifications, false);
    assert.match(settings.error, /桌面设置/);
    assert.doesNotMatch(JSON.stringify(logs), /PRIVATE/);
  } finally { fs.rmSync(directory, { recursive: true, force: true }); }
});

test("a refused shortcut names the modifier this system's keyboard has", () => {
  assert.throws(() => accelerator("Q", "darwin"), /例如 Cmd\+Shift\+Space/);
  assert.throws(() => accelerator("Q", "win32"), /例如 Ctrl\+Shift\+Space/);
  assert.equal(accelerator("Cmd+Shift+Space", "darwin"), "Command+Shift+Space");
  assert.equal(accelerator("Option+Cmd+K", "darwin"), "Command+Alt+K");
});
