"use strict";

// The native host driving the real hosting component (the Python module in
// this repository), against a stand-in for the OC registration route. This is
// the contract between the two programs; the engine that drives Agents is not
// started here.

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");
const { createHosting } = require("../lib/hosting.cjs");

const repository = path.resolve(__dirname, "..", "..", "..", "..");
const component = path.join(repository, "hosting");
const python = [process.env.OC_DESKTOP_PYTHON, path.join(repository, ".venv", "bin", "python"), "python3"]
  .find((candidate) => {
    if (!candidate) return false;
    try { execFileSync(candidate, ["-c", "import oc_hosting.hosting"], { cwd: component, stdio: "ignore" }); return true; }
    catch { return false; }
  });

const MACHINE_CREDENTIAL = "oc_hand_integration-machine-credential";
const CODE = "oc_bootstrap_integration-code-0001";

function fakeOc() {
  const seen = [];
  const server = http.createServer((request, response) => {
    let body = "";
    request.on("data", (chunk) => { body += chunk; });
    request.on("end", () => {
      seen.push({ method: request.method, url: request.url, authorization: request.headers.authorization, body });
      const answer = (status, value) => { response.writeHead(status, { "content-type": "application/json" }); response.end(JSON.stringify(value)); };
      if (request.method === "POST" && request.url === "/v1/account/hosting/register") {
        if (request.headers.authorization !== `Bearer ${CODE}`) return answer(401, { error: "unauthorized" });
        return answer(201, { ok: true, token: MACHINE_CREDENTIAL, label: "laptop-hosting",
          principal_ref: "principal://alice", machine_ref: JSON.parse(body).machine_ref });
      }
      return answer(404, { error: "not_found" });
    });
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve({ server, seen, origin: `http://127.0.0.1:${server.address().port}` })));
}

test("the native host and the real component agree on registration, folders, limits and removal", { skip: !python && "no Python with the hosting component" }, async () => {
  const oc = await fakeOc();
  const stateRoot = fs.mkdtempSync(path.join(os.tmpdir(), "oc-hosting-real-"));
  const project = path.join(stateRoot, "work", "demo");
  fs.mkdirSync(project, { recursive: true });
  const launched = [];
  const { spawn } = require("node:child_process");
  // One Agent that is not installed here, so probing starts nothing on this computer.
  const catalog = path.join(stateRoot, "catalog.json");
  fs.writeFileSync(catalog, JSON.stringify({ schema: "oc.agent-catalog/1", agents: [{ id: "nowhere", name: "Nowhere",
    hosting: { detect: ["oc-test-no-such-agent"], launch: { kind: "cli", command: ["oc-test-no-such-agent", "acp"] },
      install_hint: "install it", login_hint: ["oc-test-no-such-agent", "login"] } }] }));
  const environment = { ...process.env, OC_HOSTING_CATALOG: catalog };
  const removed = [];
  const hosting = createHosting({
    command: { file: python, args: ["-m", "oc_hosting"], cwd: component, env: {} },
    stateRoot, label: "Integration Laptop", environment,
    getConnection: () => ({ origin: oc.origin, signedIn: true }),
    requestToken: async () => CODE,
    removeMachine: async (machine) => { removed.push(machine); },
    // Control requests run for real; the long-running process is observed, not started,
    // because it needs the Agent engine.
    spawnProcess: (file, args, options) => {
      if (args.at(-1) === "hosting") return spawn(file, args, options);
      launched.push(args);
      const { EventEmitter } = require("node:events");
      const child = new EventEmitter();
      child.stdin = new EventEmitter(); child.stdin.end = () => queueMicrotask(() => child.emit("exit", 0));
      child.kill = () => queueMicrotask(() => child.emit("exit", null));
      return child;
    },
  });
  try {
    assert.equal((await hosting.refresh()).enabled, false);
    const on = await hosting.enable();
    assert.deepEqual({ enabled: on.enabled, machineLabel: on.machineLabel }, { enabled: true, machineLabel: "Integration Laptop" });
    assert.deepEqual(launched, [["-m", "oc_hosting", "run", "--owned"]]);
    // The Agents are checked right away, one row per hosting entry of the directory.
    const checked = await new Promise((resolve) => {
      const wait = () => (hosting.state().agents ? resolve(hosting.state()) : setTimeout(wait, 50));
      wait();
    });
    assert.deepEqual(checked.agents.map((row) => [row.id, row.state, row.loginHint, row.installHint]),
      [["nowhere", "not-installed", "oc-test-no-such-agent login", "install it"]]);
    assert.equal(typeof checked.agents[0].checkedAt, "string");
    // The component registered with the code it was handed on its input...
    assert.equal(oc.seen.length, 1);
    assert.deepEqual(JSON.parse(oc.seen[0].body), { machine_ref: "machine://integration-laptop", machine_label: "Integration Laptop" });
    // ...keeps the credential in its own private file inside the application's state...
    const credential = path.join(stateRoot, "hosting", "config", "credentials", "machine");
    assert.equal(fs.readFileSync(credential, "utf8").trim(), MACHINE_CREDENTIAL);
    if (process.platform !== "win32") assert.equal(fs.statSync(credential).mode & 0o077, 0);
    // ...and never says it back.
    assert.equal(JSON.stringify(hosting.state()).includes(MACHINE_CREDENTIAL), false);

    const mapped = await hosting.addProject("demo", project);
    assert.deepEqual(mapped.projects, { demo: fs.realpathSync(project) });
    await assert.rejects(hosting.addProject("demo", path.join(stateRoot, "missing")), (error) => error.code === "invalid_project");
    await assert.rejects(hosting.addProject("home", os.homedir()), (error) => error.code === "invalid_project");
    const limited = await hosting.configure({ concurrency: 2, confirm: "never", autostart: true, allowedAgents: ["nowhere"] });
    assert.deepEqual({ concurrency: limited.concurrency, confirm: limited.confirm, autostart: limited.autostart,
      allowedAgents: limited.allowedAgents }, { concurrency: 2, confirm: "never", autostart: true, allowedAgents: ["nowhere"] });
    await assert.rejects(hosting.configure({ allowedAgents: ["not-in-the-directory"] }), (error) => error.code === "invalid_request");
    assert.deepEqual((await hosting.removeProject("demo")).projects, {});

    const gone = await hosting.remove();
    assert.deepEqual({ enabled: gone.enabled, running: gone.running }, { enabled: false, running: false });
    assert.deepEqual(removed, ["machine://integration-laptop"]);
    assert.equal(fs.existsSync(credential), false);
    // A spent code is refused in the component's own closed vocabulary.
    const refused = createHosting({
      command: { file: python, args: ["-m", "oc_hosting"], cwd: component, env: {} }, stateRoot, environment,
      getConnection: () => ({ origin: oc.origin, signedIn: true }), requestToken: async () => "oc_bootstrap_already-spent-code-0",
      spawnProcess: spawn,
    });
    await assert.rejects(refused.enable(), (error) => error.code === "registration_failed");
  } finally {
    await hosting.shutdown();
    await new Promise((resolve) => oc.server.close(resolve));
    fs.rmSync(stateRoot, { recursive: true, force: true });
  }
});
