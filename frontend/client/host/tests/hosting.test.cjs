"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {
  createHosting, hostingCommand, linuxAutostart, machineLabel, MANIFEST_SCHEMA, RESTART_DELAYS_MS, terminalLaunch,
} = require("../lib/hosting.cjs");

const ORIGIN = "https://oc.example";
const SECRET = "oc_bootstrap_one-time-code-000000";

/** A stand-in for the bundled component: answers control requests, and "runs" until its input closes. */
function component({ failRun = () => false, agentError = null } = {}) {
  const state = { enabled: false, oc_url: null, projects: {}, confirm: "project-files", autostart: false, concurrency: 1, allowed_agents: [],
    machine: "machine://laptop", machine_label: "Laptop" };
  const calls = [];
  const runs = [];
  const spawnProcess = (file, args, options) => {
    const child = new EventEmitter();
    child.stdout = new EventEmitter(); child.stdout.setEncoding = () => {};
    child.stderr = new EventEmitter();
    child.stdin = new EventEmitter();
    child.kill = () => { child.killed = true; queueMicrotask(() => child.emit("exit", null)); };
    const action = args.at(-1) === "hosting" ? "hosting" : "run";
    calls.push({ file, args, env: options.env, action });
    if (action === "run") {
      runs.push(child);
      child.stdin.end = () => { child.inputClosed = true; queueMicrotask(() => child.emit("exit", 0)); };
      if (failRun(runs.length)) queueMicrotask(() => child.emit("exit", 1));
      return child;
    }
    child.stdin.end = (raw) => {
      const request = JSON.parse(raw);
      calls.at(-1).request = request;
      let answer = { ok: true };
      if (request.action === "enable") {
        if (request.token !== SECRET) answer = { ok: false, code: "registration_failed", message: "安装码无效" };
        else Object.assign(state, { enabled: true, oc_url: request.oc_url, machine_label: request.label });
      } else if (request.action === "disable") Object.assign(state, { enabled: false, oc_url: null });
      else if (request.action === "project-add") {
        if (request.folder === "/") answer = { ok: false, code: "invalid_project", message: "no" };
        else state.projects[request.project] = request.folder;
      } else if (request.action === "project-remove") delete state.projects[request.project];
      else if (request.action === "configure") Object.assign(state, request.settings);
      else if (request.action === "agents") answer = { ok: true, engine_ready: agentError === null, engine_error: agentError,
        agents: [{ id: "claude", name: "Claude Code", state: agentError ? "unknown" : "ready", allowed: true,
          checked_at: agentError ? null : "2026-11-24T08:00:00Z",
          install_hint: "npm install -g @anthropic-ai/claude-code", login_hint: "claude /login", login_command: ["claude", "/login"] },
        { id: "codex", name: "Codex", state: agentError ? "unknown" : "needs-auth", allowed: true,
          checked_at: agentError ? null : "2026-11-24T08:00:00Z",
          install_hint: "npm install -g @openai/codex", login_hint: "codex login", login_command: ["codex", "login"] }] };
      if (answer.ok) answer = { ...answer, schema: "oc.hosting/1", ...state, holds: [], budgets: { tasks_started: 0, max_tasks_per_day: 8 } };
      queueMicrotask(() => { child.stdout.emit("data", JSON.stringify(answer)); child.emit("close", answer.ok ? 0 : 1); });
    };
    return child;
  };
  return { state, calls, runs, spawnProcess };
}

/** The running component writes one state line. */
function say(child, state, reason = null) {
  child.stdout.emit("data", `${JSON.stringify({ event: "state", state, reason })}\n`);
}

function harness(options = {}) {
  const stateRoot = fs.mkdtempSync(path.join(os.tmpdir(), "oc-hosting-"));
  const fake = component(options);
  const timers = [];
  const events = [];
  const logged = [];
  const connection = { origin: ORIGIN, signedIn: true };
  const removed = [];
  const terminals = [];
  const autostarts = [];
  let tokens = 0;
  const hosting = createHosting({
    command: options.command === null ? null : { file: "/bundle/oc-hosting", args: ["-m", "x"], cwd: "/bundle", env: { OC_BUNDLED: "1" } },
    stateRoot, label: "Laptop", spawnProcess: fake.spawnProcess,
    getConnection: () => connection,
    requestToken: async () => { tokens += 1; if (options.refuseToken) throw new Error("403"); return SECRET; },
    removeMachine: async (machine) => { removed.push(machine); },
    onChange: (state) => events.push(state), log: (entry) => logged.push(entry),
    environment: { PATH: "/usr/bin", PYTHONHOME: "/someone/else", HOME: "/home/person" },
    schedule: (callback, delay) => { const timer = { callback, delay, cancelled: false }; timers.push(timer); return timer; },
    cancel: (timer) => { if (timer) timer.cancelled = true; },
    nodePath: "/Applications/OC.app/Contents/MacOS/OC",
    openTerminal: async (argv) => { if (options.noTerminal) throw new Error("none"); terminals.push(argv); },
    setAutostart: async (enabled) => { autostarts.push(enabled); },
  });
  const flush = async () => { for (let index = 0; index < 20; index += 1) await new Promise((resolve) => setImmediate(resolve)); };
  const fire = async (predicate = () => true) => {
    const timer = timers.find((item) => !item.cancelled && !item.fired && predicate(item));
    assert.ok(timer, "a pending timer was expected");
    timer.fired = true; timer.callback(); await flush();
  };
  return { hosting, fake, timers, events, logged, connection, removed, flush, fire, stateRoot, terminals, autostarts,
    tokens: () => tokens };
}

test("the bundled component is found only through its own manifest, never outside its folder", () => {
  const files = new Map();
  const options = { packaged: true, resourcesPath: "/app/resources", exists: (file) => files.has(file), read: (file) => files.get(file) };
  assert.equal(hostingCommand(options), null, "a build without the component reports none");
  const manifest = path.join("/app/resources", "hosting", "hosting.json");
  for (const bad of [{ schema: "other", file: "bin/x" }, { schema: MANIFEST_SCHEMA, file: "/usr/bin/python3" },
    { schema: MANIFEST_SCHEMA, file: "../../evil" }, { schema: MANIFEST_SCHEMA, file: "bin/missing" }, "not json"]) {
    files.set(manifest, typeof bad === "string" ? bad : JSON.stringify(bad));
    assert.equal(hostingCommand(options), null, JSON.stringify(bad));
  }
  files.set(manifest, JSON.stringify({ schema: MANIFEST_SCHEMA, file: "python/bin/python3", args: ["-s", "-m", "oc_hosting"],
    env: { PYTHONNOUSERSITE: "1", "bad key": "x", LOWER: 3 } }));
  files.set(path.join("/app/resources", "hosting", "python/bin/python3"), "");
  assert.deepEqual(hostingCommand(options), {
    file: path.join("/app/resources", "hosting", "python/bin/python3"), cwd: path.join("/app/resources", "hosting"),
    env: { PYTHONNOUSERSITE: "1" }, args: ["-s", "-m", "oc_hosting"],
  });
  // A development run names its checkout explicitly; a packaged build ignores that variable.
  const dev = { OC_DESKTOP_HOSTING_COMMAND: JSON.stringify({ file: "python3", args: ["-m", "oc_hosting"], cwd: "/repo/hosting" }) };
  assert.deepEqual(hostingCommand({ packaged: false, resourcesPath: "/x", environment: dev }),
    { file: "python3", args: ["-m", "oc_hosting"], cwd: "/repo/hosting", env: {} });
  assert.equal(hostingCommand({ packaged: false, resourcesPath: "/x", environment: {} }), null);
  assert.equal(hostingCommand({ ...options, environment: dev }).file.includes("resources"), true);
  assert.equal(machineLabel("Ada's-MacBook\n"), "Ada s-MacBook");
  assert.equal(machineLabel(""), "这台电脑");
});

test("a build without the component says so and does nothing", async () => {
  const { hosting, fake } = harness({ command: null });
  assert.deepEqual({ available: hosting.state().available, reason: hosting.state().reason, phase: hosting.state().phase },
    { available: false, reason: "not_bundled", phase: "unavailable" });
  await assert.rejects(hosting.enable(), (error) => error.code === "not_bundled");
  await hosting.resume();
  assert.equal(fake.calls.length, 0);
});

test("turning hosting on registers this computer once, starts the owned process and keeps every secret out of the state", async () => {
  const { hosting, fake, events, logged, tokens, stateRoot, flush, timers } = harness();
  const state = await hosting.enable();
  assert.equal(state.phase, "starting");
  assert.equal(tokens(), 1);
  const enable = fake.calls.find((call) => call.request?.action === "enable");
  // The one-time code travels on the component's input, never on its command line.
  assert.deepEqual(enable.request, { action: "enable", oc_url: ORIGIN, token: SECRET, label: "Laptop" });
  assert.equal(fake.calls.some((call) => call.args.join(" ").includes(SECRET)), false);
  const run = fake.calls.find((call) => call.action === "run");
  assert.deepEqual(run.args, ["-m", "x", "run", "--owned"]);
  // The component keeps its files inside the application's own state, and a
  // person's Python settings cannot reconfigure it.
  assert.equal(run.env.OC_HOSTING_HOME, path.join(stateRoot, "hosting"));
  assert.equal(run.env.OC_HOSTING_NODE, "/Applications/OC.app/Contents/MacOS/OC");
  assert.equal(run.env.OC_HOSTING_ROOT, "/bundle");
  assert.equal(run.env.OC_BUNDLED, "1");
  assert.equal("PYTHONHOME" in run.env, false);
  // Nothing is inferred from time: until the component says so, it is starting.
  assert.equal(timers.some((timer) => timer.delay === 1_500), false);
  await flush();
  assert.deepEqual({ phase: hosting.state().phase, status: hosting.state().status }, { phase: "starting", status: null });
  // Turning it on asks which Agents are ready without the person pressing anything.
  assert.equal(fake.calls.some((call) => call.request?.action === "agents"), true);
  assert.deepEqual(hosting.state().agents.map((agent) => [agent.id, agent.state, agent.loginHint]),
    [["claude", "ready", "claude /login"], ["codex", "needs-auth", "codex login"]]);
  assert.deepEqual(Object.keys(hosting.state().agents[0]).sort(),
    ["allowed", "checkedAt", "id", "installHint", "label", "loginHint", "state"]);
  say(fake.runs[0], "starting");
  say(fake.runs[0], "degraded", "no-project-folder");
  await flush();
  assert.deepEqual({ phase: hosting.state().phase, status: hosting.state().status, degradedReason: hosting.state().degradedReason,
    enabled: hosting.state().enabled, running: hosting.state().running },
  { phase: "on", status: "degraded", degradedReason: "no-project-folder", enabled: true, running: true });
  // A reason outside the closed set is not passed on; other output is ignored.
  fake.runs[0].stdout.emit("data", 'not json\n{"event":"state","state":"degraded","reason":"made-up"}\n');
  await flush();
  assert.equal(hosting.state().degradedReason, null);
  say(fake.runs[0], "ready");
  await flush();
  assert.deepEqual({ status: hosting.state().status, degradedReason: hosting.state().degradedReason }, { status: "ready", degradedReason: null });
  for (const text of [JSON.stringify(events), JSON.stringify(logged), JSON.stringify(hosting.state())]) {
    assert.equal(text.includes(SECRET), false);
  }
  assert.deepEqual(logged.map((entry) => `${entry.stage}:${entry.result}`).filter((entry) => !entry.startsWith("state:")),
    ["register:begin", "register:ok", "start:ok"]);

  // Turning it off closes the owner channel so Tasks are handed back; the computer stays registered.
  const off = await hosting.disable();
  assert.equal(fake.runs[0].inputClosed, true);
  assert.deepEqual({ phase: off.phase, enabled: off.enabled, running: off.running, status: off.status },
    { phase: "off", enabled: true, running: false, status: null });
  // On again: no second registration.
  await hosting.enable();
  assert.equal(tokens(), 1);
  assert.equal(fake.runs.length, 2);
});

test("hosting needs a connected, signed-in OC, and a refused registration starts nothing", async () => {
  const signedOut = harness();
  signedOut.connection.signedIn = false;
  await assert.rejects(signedOut.hosting.enable(), (error) => error.code === "not_connected");
  assert.equal(signedOut.fake.calls.length, 0);

  const refused = harness({ refuseToken: true });
  await assert.rejects(refused.hosting.enable(), (error) => error.code === "registration_refused");
  assert.equal(refused.fake.runs.length, 0);
  assert.equal(refused.hosting.state().error, "registration_refused");
  assert.equal(refused.hosting.state().phase, "off");
});

test("a process that dies is restarted a bounded number of times, then the person is told", async () => {
  const { hosting, fake, fire, flush } = harness({ failRun: () => true });
  await hosting.enable();
  await flush();
  for (const delay of RESTART_DELAYS_MS) {
    assert.equal(hosting.state().phase, "starting");
    await fire((timer) => timer.delay === delay);
  }
  assert.equal(fake.runs.length, RESTART_DELAYS_MS.length + 1);
  assert.deepEqual({ phase: hosting.state().phase, error: hosting.state().error }, { phase: "error", error: "keeps_stopping" });
  // Nothing is left scheduled, and a later application start does not bring it back by itself.
  await hosting.resume();
  assert.equal(fake.runs.length, RESTART_DELAYS_MS.length + 1);
});

test("hosting left on comes back at the next start, and never for another OC or a signed-out computer", async () => {
  const first = harness();
  await first.hosting.enable();
  await first.hosting.shutdown();
  assert.equal(first.fake.runs[0].inputClosed, true);
  // The same state, a new application process.
  const next = (connection) => {
    const fake = component();
    Object.assign(fake.state, first.fake.state);
    const hosting = createHosting({
      command: { file: "/bundle/oc-hosting", args: [], env: {} }, stateRoot: first.stateRoot, spawnProcess: fake.spawnProcess,
      getConnection: () => connection, requestToken: async () => SECRET, schedule: () => ({}), cancel: () => {},
    });
    return { hosting, fake };
  };
  const same = next({ origin: ORIGIN, signedIn: true });
  await same.hosting.resume();
  assert.equal(same.fake.runs.length, 1);
  for (const connection of [{ origin: "https://other.example", signedIn: true }, { origin: ORIGIN, signedIn: false }, null]) {
    const other = next(connection);
    await other.hosting.resume();
    assert.equal(other.fake.runs.length, 0, JSON.stringify(connection));
    // Registered for one OC is never shown as registered for another.
    assert.equal(other.hosting.state().enabled, connection?.origin === ORIGIN);
  }
});

test("a changed connection stops hosting for the old OC", async () => {
  const { hosting, fake, connection, flush } = harness();
  await hosting.enable();
  say(fake.runs[0], "ready");
  await flush();
  connection.origin = "https://other.example";
  await hosting.connectionChanged();
  assert.equal(fake.runs[0].inputClosed, true);
  assert.deepEqual({ running: hosting.state().running, enabled: hosting.state().enabled }, { running: false, enabled: false });
});

test("folders, limits and Agents are set through the component, and bad input never reaches it", async () => {
  const { hosting, fake } = harness();
  await hosting.enable();
  const mapped = await hosting.addProject("demo", "/work/demo");
  assert.deepEqual(mapped.projects, { demo: "/work/demo" });
  for (const [project, folder] of [["../x", "/work/demo"], ["demo", "relative/folder"], ["", "/work"]]) {
    await assert.rejects(hosting.addProject(project, folder), (error) => error.code === "invalid_project");
  }
  await assert.rejects(hosting.addProject("root", "/"), (error) => error.code === "invalid_project");
  const before = fake.calls.length;
  for (const settings of [{}, { concurrency: 99 }, { fullAccess: true }, { confirm: "always" }, { autostart: "yes" },
    { allowedAgents: ["Not An Id"] }, { ocUrl: "https://evil" }, null]) {
    await assert.rejects(hosting.configure(settings), (error) => error.code === "invalid_request");
  }
  assert.equal(fake.calls.length, before, "invalid settings start no process");
  // A limit changed while hosting runs is applied by restarting the owned process.
  const runs = fake.runs.length;
  const configured = await hosting.configure({ confirm: "ask", concurrency: 2, allowedAgents: ["claude"] });
  assert.deepEqual({ confirm: configured.confirm, concurrency: configured.concurrency, allowedAgents: configured.allowedAgents },
    { confirm: "ask", concurrency: 2, allowedAgents: ["claude"] });
  assert.equal(fake.calls.filter((call) => call.request?.action === "configure").at(-1).request.settings.confirm, "ask");
  assert.equal(fake.runs.length, runs + 1);
  const detected = await hosting.detectAgents();
  assert.equal(detected.agents[0].installHint, "npm install -g @anthropic-ai/claude-code");
  assert.equal(detected.engineReady, true);
  assert.deepEqual((await hosting.removeProject("demo")).projects, {});
});

test("an engine-wide Agent check failure is explicit without exposing its raw detail", async () => {
  const { hosting, logged } = harness({ agentError: "PermissionError: C:\\private\\probe" });
  const detected = await hosting.detectAgents();
  assert.equal(detected.engineReady, false);
  assert.equal(detected.error, "agent_probe_failed");
  assert.equal(JSON.stringify(detected).includes("private"), false);
  assert.deepEqual(detected.agents.map((agent) => [agent.state, agent.checkedAt]),
    [["unknown", null], ["unknown", null]]);
  assert.deepEqual(logged.at(-1), { event: "hosting", stage: "agents", result: "failed", code: "agent_probe_failed" });
});

test("autostart is a setting of the component applied to the system without restarting hosting", async () => {
  const { hosting, fake, autostarts } = harness();
  await hosting.enable();
  const runs = fake.runs.length;
  const on = await hosting.configure({ autostart: true });
  assert.equal(on.autostart, true);
  assert.deepEqual(autostarts, [true]);
  assert.equal(fake.runs.length, runs, "a login item is not a hosting limit");
});

test("application resume reconciles the system login item from the persisted hosting preference", async () => {
  const { hosting, fake, autostarts } = harness();
  await hosting.enable();
  await hosting.configure({ autostart: true });
  await hosting.shutdown();
  autostarts.length = 0;
  await hosting.resume();
  assert.equal(fake.runs.length, 2);
  assert.deepEqual(autostarts, [true]);
});

test("an Agent's login opens in the system terminal with the directory's command", async () => {
  const { hosting, terminals } = harness();
  await assert.rejects(hosting.openLogin("codex"), (error) => error.code === "no_login_command");
  await hosting.enable();
  await hosting.openLogin("codex");
  assert.deepEqual(terminals, [["codex", "login"]]);
  await assert.rejects(hosting.openLogin("../x"), (error) => error.code === "invalid_request");
  const none = harness({ noTerminal: true });
  await none.hosting.enable();
  await assert.rejects(none.hosting.openLogin("claude"), (error) => error.code === "terminal_failed");
});

test("the terminal command is built per system and refuses anything but plain words", () => {
  assert.deepEqual(terminalLaunch(["codex", "login"], { platform: "win32" }),
    { file: "cmd.exe", args: ["/d", "/c", "start", "", "cmd.exe", "/k", "codex", "login"] });
  const mac = terminalLaunch(["claude", "/login"], { platform: "darwin" });
  assert.equal(mac.file, "osascript");
  assert.match(mac.args[1], /do script "claude \/login"/);
  const which = (name) => (name === "konsole" ? "/usr/bin/konsole" : null);
  assert.deepEqual(terminalLaunch(["gemini"], { platform: "linux", which }), { file: "/usr/bin/konsole", args: ["-e", "gemini"] });
  assert.deepEqual(terminalLaunch(["codex", "login"], { platform: "linux", which: (name) => (name === "gnome-terminal" ? "/g" : null) }),
    { file: "/g", args: ["--", "codex", "login"] });
  assert.equal(terminalLaunch(["codex"], { platform: "linux", which: () => null }), null);
  for (const bad of [[], ["rm;", "-rf"], ["a b"], ["$(x)"], "codex login"]) assert.equal(terminalLaunch(bad, { platform: "darwin" }), null);
});

test("on Linux the autostart entry is a desktop file that can be removed again", () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), "oc-autostart-"));
  const file = linuxAutostart({ enabled: true, home, executable: "/opt/OC/oc", environment: {} });
  assert.equal(file, path.join(home, ".config", "autostart", "oc-hosting.desktop"));
  assert.match(fs.readFileSync(file, "utf8"), /^Exec="\/opt\/OC\/oc"$/m);
  linuxAutostart({ enabled: false, home, executable: "/opt/OC/oc", environment: {} });
  assert.equal(fs.existsSync(file), false);
});

test("removing this computer stops hosting, withdraws its credential at the OC and forgets the local one", async () => {
  const { hosting, fake, removed, logged } = harness();
  await hosting.enable();
  const gone = await hosting.remove();
  assert.equal(fake.runs[0].inputClosed, true);
  assert.deepEqual(removed, ["machine://laptop"]);
  assert.equal(fake.calls.some((call) => call.request?.action === "disable"), true);
  assert.deepEqual({ enabled: gone.enabled, running: gone.running, phase: gone.phase }, { enabled: false, running: false, phase: "off" });
  assert.equal(logged.at(-1).stage, "remove");
});

test("the release build stages the component with the manifest the application reads", () => {
  const { stage } = require("../scripts/stage-hosting.cjs");
  const bundle = fs.mkdtempSync(path.join(os.tmpdir(), "oc-hosting-bundle-"));
  fs.mkdirSync(path.join(bundle, "bin"));
  fs.writeFileSync(path.join(bundle, "bin", "oc-hosting"), "#!/bin/sh\n", { mode: 0o755 });
  fs.mkdirSync(path.join(bundle, "python"));
  fs.writeFileSync(path.join(bundle, "python", "python.exe"), "");
  fs.mkdirSync(path.join(bundle, "product", "oc_hosting"), { recursive: true });
  fs.writeFileSync(path.join(bundle, "product", "oc_hosting", "catalog.json"), JSON.stringify({ schema: "oc.agent-catalog/1", agents: [
    { id: "claude", hosting: { launch: { kind: "adapter", adapter: "claude-agent-acp" } } },
    { id: "opencode", hosting: { launch: { kind: "cli", command: ["opencode", "acp"] } } }] }));
  const adapters = fs.mkdtempSync(path.join(os.tmpdir(), "oc-hosting-adapters-"));
  fs.mkdirSync(path.join(adapters, "claude-agent-acp", "dist"), { recursive: true });
  fs.writeFileSync(path.join(adapters, "claude-agent-acp", "dist", "index.js"), "");
  fs.writeFileSync(path.join(adapters, "claude-agent-acp", "adapter.json"), JSON.stringify({
    schema: "oc.hosting-adapter/1", name: "claude-agent-acp", version: "1.2.3", entry: "dist/index.js" }));
  const resources = fs.mkdtempSync(path.join(os.tmpdir(), "oc-hosting-resources-"));
  const destination = path.join(resources, "hosting");

  // Without its adapters the component is not staged.
  assert.throws(() => stage(bundle, destination, "linux", { adapters: undefined }), /adapter claude-agent-acp/);
  stage(bundle, destination, "linux", { adapters });
  const unix = hostingCommand({ packaged: true, resourcesPath: resources });
  assert.equal(unix.file, path.join(destination, "bin", "oc-hosting"));
  assert.deepEqual(unix.args, []);
  assert.equal(unix.env.OC_HOSTING_ROOT, destination);
  assert.equal(unix.env.OC_HOSTING_CATALOG, `${destination}/catalog.json`);
  assert.equal(fs.existsSync(path.join(destination, "catalog.json")), true);
  assert.equal(fs.existsSync(path.join(destination, "adapters", "claude-agent-acp", "dist", "index.js")), true);
  assert.equal(fs.statSync(unix.file).mode & 0o111, 0o111, "the launcher stays executable");

  stage(bundle, destination, "win32", { adapters });
  const windows = hostingCommand({ packaged: true, resourcesPath: resources });
  assert.equal(windows.file, path.join(destination, "python", "python.exe"));
  assert.deepEqual(windows.args, ["-s", "-m", "oc_hosting"]);
  // The module path follows the application wherever it was installed.
  assert.equal(windows.env.PYTHONPATH, `${destination}\\product`);
  assert.equal(windows.env.PYTHONSAFEPATH, "1");

  fs.rmSync(path.join(bundle, "bin"), { recursive: true });
  assert.throws(() => stage(bundle, destination, "linux", { adapters }), /bin\/oc-hosting/);
});
