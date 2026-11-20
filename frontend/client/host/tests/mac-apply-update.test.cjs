"use strict";

// The macOS update script, run on whatever system the tests run on, with
// stand-ins for the macOS tools (ditto, codesign, spctl, plutil, open ...) and
// a stand-in application bundle. This proves the order of the steps, the
// swap, the way back and the receipt. It proves nothing about how the real
// tools behave on a Mac: that is the acceptance run on real hardware.

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { lastUpdateResult } = require("../lib/desktop-updater.cjs");
const { MAC_RECEIPT_SCHEMA } = require("../lib/mac-updater.cjs");

const script = path.join(__dirname, "..", "scripts", "mac-apply-update.sh");
const has = (file, args = ["--version"]) => spawnSync(file, args, { encoding: "utf8" }).status === 0;
const usable = process.platform !== "win32" && has("python3") && has("tar") && (has("sha256sum") || has("shasum"))
  && spawnSync("sh", ["-c", "exit 0"]).status === 0;
// macOS runs /bin/sh as bash in POSIX mode; use it as well where it exists.
const shells = [["sh"], ...(has("bash") ? [["bash", "--posix"]] : [])];

const TOOLS = {
  ditto: '#!/bin/sh\n# ditto -x -k <archive> <directory>\nexec tar -xf "$3" -C "$4"\n',
  shasum: '#!/bin/sh\n# shasum -a 256 <file>\nif command -v sha256sum >/dev/null; then exec sha256sum "$3"; else exec shasum -a 256 "$3"; fi\n',
  plutil: '#!/bin/sh\nfor last; do :; done\nexec cat "$(dirname "$last")/_version"\n',
  spctl: '#!/bin/sh\nfor last; do :; done\n[ "$(cat "$last/Contents/_signature")" != "devid-rejected" ]\n',
  codesign: `#!/bin/sh
for last; do :; done
state=$(cat "$last/Contents/_signature")
case "$1" in
  -dv)
    case "$state" in
      none) echo "$last: code object is not signed at all" >&2; exit 1 ;;
      adhoc) echo "Signature=adhoc" >&2; echo "TeamIdentifier=not set" >&2 ;;
      *) echo "Authority=Developer ID Application: Example (TEAM123456)" >&2; echo "TeamIdentifier=TEAM123456" >&2 ;;
    esac ;;
  --verify) [ "$state" != "devid-broken" ] ;;
esac
`,
  open: '#!/bin/sh\necho "open $*" >>"$OC_TEST_LOG"\n',
  curl: '#!/bin/sh\necho "curl" >>"$OC_TEST_LOG"\nprintf \'{"schema":"oc.server-info/1","api_contract":1}\'\n',
  ps: '#!/bin/sh\nexit 0\n',
  stat: '#!/bin/sh\n# stat -f %d <path>: the device a path is on\nexec stat -c %d "$3"\n',
};

// The stand-in facade: answers status/start/stop from a small behaviour file
// inside its own bundle, and records every call.
const FACADE = `
import json, os, sys
from pathlib import Path
request = json.load(sys.stdin)
runtime = Path(os.environ["OC_NATIVE_RUNTIME"])
behaviour = json.loads((runtime / "_behaviour.json").read_text())
with open(os.environ["OC_TEST_LOG"], "a") as log:
    log.write(f"runtime {behaviour['name']} {request['action']}\\n")
counter = runtime / "_calls"
calls = int(counter.read_text()) + 1 if counter.exists() else 1
counter.write_text(str(calls))
if request["action"] in behaviour.get("slow", []) or calls == behaviour.get("slowCall"):
    import time
    time.sleep(60)
if request["action"] in behaviour.get("fail", []):
    print(json.dumps({"ok": False, "error": {"message": "refused"}}))
    sys.exit(1)
if request["action"] in behaviour.get("damage", []):
    (Path(request["stateRoot"]).parent / "Application Support" / "OC" / "oc-device-sessions.json").write_text("{}")
phase = {"status": behaviour.get("phase", "stopped"), "start": behaviour.get("started", "ready"), "stop": "stopped"}[request["action"]]
mode = behaviour.get("mode")
print(json.dumps({"ok": True, "result": {"mode": mode, "phase": phase if mode else "unconfigured"}}))
`;

function bundle(directory, { version, signature = "adhoc", release, behaviour = {} }) {
  const app = path.join(directory, "OC.app");
  const runtime = path.join(app, "Contents", "Resources", "runtime");
  for (const part of [path.join(app, "Contents", "MacOS"), path.join(runtime, "python", "bin"), path.join(runtime, "facade", "desktop")]) {
    fs.mkdirSync(part, { recursive: true });
  }
  fs.writeFileSync(path.join(app, "Contents", "MacOS", "OC"), `stand-in ${version}\n`);
  fs.writeFileSync(path.join(app, "Contents", "Info.plist"), "stand-in\n");
  fs.writeFileSync(path.join(app, "Contents", "_version"), `${version}\n`);
  fs.writeFileSync(path.join(app, "Contents", "_signature"), `${signature}\n`);
  fs.writeFileSync(path.join(runtime, "runtime.json"), JSON.stringify({
    schema: "contextoctopus.native-bundle/1", release_id: release ?? `${version}-0123456789ab`,
  }));
  fs.writeFileSync(path.join(runtime, "_behaviour.json"), JSON.stringify({ name: version, ...behaviour }));
  fs.writeFileSync(path.join(runtime, "python", "bin", "python3"), '#!/bin/sh\nexec python3 "$@"\n', { mode: 0o755 });
  fs.writeFileSync(path.join(runtime, "facade", "desktop", "__init__.py"), "");
  fs.writeFileSync(path.join(runtime, "facade", "desktop", "runtime.py"), FACADE);
  return app;
}

function fixture(context, { installed = {}, candidate = {}, local = false } = {}) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "oc-mac-update-")));
  context.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const paths = {
    // The real profile is "~/Library/Application Support/OC": every path the script takes may hold a space.
    root, tools: path.join(root, "tools"), applications: path.join(root, "My Applications"),
    state: path.join(root, "oc state"), profile: path.join(root, "Application Support", "OC"),
    transaction: path.join(root, "Application Support", "OC", "updates", "transactions", "0.4.18-to-0.4.19"),
    receipt: path.join(root, "Application Support", "OC", "updates", "last-update.json"), log: path.join(root, "calls.log"),
    archive: path.join(root, "OC-0.4.19-mac-arm64.zip"),
  };
  for (const directory of [paths.tools, paths.applications, paths.state, paths.transaction]) fs.mkdirSync(directory, { recursive: true });
  for (const [name, body] of Object.entries(TOOLS)) fs.writeFileSync(path.join(paths.tools, name), body, { mode: 0o755 });
  fs.writeFileSync(paths.log, "");
  fs.writeFileSync(path.join(paths.profile, "oc-install-id"), "a".repeat(32));
  fs.writeFileSync(path.join(paths.profile, "oc-device-sessions.json"), '{"sealed":true}');
  const mode = local ? "create" : null;
  paths.app = bundle(paths.applications, { version: "0.4.18", behaviour: { mode }, ...installed,
    ...(installed.behaviour ? { behaviour: { mode, ...installed.behaviour } } : {}) });
  const staging = path.join(root, "staging");
  fs.mkdirSync(staging);
  bundle(staging, { version: "0.4.19", behaviour: { mode }, ...candidate,
    ...(candidate.behaviour ? { behaviour: { mode, ...candidate.behaviour } } : {}) });
  assert.equal(spawnSync("tar", ["-cf", paths.archive, "-C", staging, "OC.app"]).status, 0);
  if (local) {
    fs.mkdirSync(path.join(paths.state, "instance", "config"), { recursive: true });
    fs.mkdirSync(path.join(paths.state, "instance", "data", "oc", "state"), { recursive: true });
    fs.writeFileSync(path.join(paths.state, "instance", "config", "native.json"),
      JSON.stringify({ instance_id: "inst_1", created_at: "2026-11-01T00:00:00Z" }));
    const made = spawnSync("python3", ["-c", `
import sqlite3, sys
connection = sqlite3.connect(sys.argv[1])
connection.execute("CREATE TABLE project (id TEXT)")
connection.executemany("INSERT INTO project VALUES (?)", [("a",), ("b",)])
connection.commit()`, path.join(paths.state, "instance", "data", "oc", "state", "oc.db")]);
    assert.equal(made.status, 0);
  }
  paths.sha256 = createHash("sha256").update(fs.readFileSync(paths.archive)).digest("hex");
  return paths;
}

function argumentsFor(paths, extra = [], overrides = {}) {
  const finished = spawnSync("sh", ["-c", "exit 0"]);
  const values = {
    "--archive": paths.archive, "--sha256": paths.sha256, "--expected-version": "0.4.19",
    "--rollback-version": "0.4.18", "--rollback-release": "0.4.18-0123456789ab",
    "--app": paths.app, "--state-root": paths.state, "--profile": paths.profile,
    "--parent-pid": String(finished.pid), "--receipt": paths.receipt, "--transaction": paths.transaction,
    "--tool-root": paths.tools, ...overrides,
  };
  return [script, ...Object.entries(values).flat(), ...extra];
}

function apply(shell, paths, extra = [], overrides = {}) {
  const result = spawnSync(shell[0], [...shell.slice(1), ...argumentsFor(paths, extra, overrides)], {
    encoding: "utf8", env: { PATH: process.env.PATH, HOME: os.homedir(), OC_TEST_LOG: paths.log }, timeout: 120_000,
  });
  const receipt = fs.existsSync(paths.receipt) ? JSON.parse(fs.readFileSync(paths.receipt, "utf8")) : null;
  const installed = fs.existsSync(path.join(paths.app, "Contents", "_version"))
    ? fs.readFileSync(path.join(paths.app, "Contents", "_version"), "utf8").trim() : null;
  return { status: result.status, stderr: result.stderr, receipt, installed,
    calls: fs.readFileSync(paths.log, "utf8").trim().split("\n").filter(Boolean),
    log: fs.existsSync(path.join(paths.transaction, "apply.log")) ? fs.readFileSync(path.join(paths.transaction, "apply.log"), "utf8") : "" };
}

/** What the client would show for this receipt, once the test marker is taken off. */
function visible(paths, receipt) {
  const { simulated, ...real } = receipt;
  assert.equal(simulated, true, "a receipt written with stand-in tools must say so");
  assert.equal(lastUpdateResult(paths.profile, MAC_RECEIPT_SCHEMA), null, "a simulated receipt is never shown");
  fs.writeFileSync(paths.receipt, JSON.stringify(real));
  return lastUpdateResult(paths.profile, MAC_RECEIPT_SCHEMA);
}

for (const shell of shells) {
  const name = shell.join(" ");
  const options = { skip: usable ? false : "needs sh, python3, tar and sha256sum or shasum" };

  test(`[${name}] a healthy update replaces the application and keeps what must be kept`, options, (context) => {
    const paths = fixture(context);
    const run = apply(shell, paths, ["--allow-unsigned"]);
    assert.equal(run.status, 0, run.log);
    assert.equal(run.installed, "0.4.19");
    assert.equal(run.receipt.status, "accepted");
    assert.equal(run.receipt.candidate.runtime_release, "0.4.19-0123456789ab");
    assert.equal(run.receipt.candidate.signature, "AdHoc");
    assert.deepEqual(run.receipt.health, { ok: true, app_version: "0.4.19", runtime_release: "0.4.19-0123456789ab",
      signature: "AdHoc", mode: null, phase: "unconfigured", server_schema: null, api_contract: null });
    assert.equal(run.receipt.preserved.ok, true);
    assert.equal(run.calls.at(-1), `open -n ${paths.app} --args --updated`);
    // A client that runs no local OC is never started or asked for a server contract.
    assert.equal(run.calls.some((call) => /start|curl/.test(call)), false);
    for (const left of ["rollback", "candidate", "failed"]) assert.equal(fs.existsSync(path.join(paths.transaction, left)), false);
    assert.deepEqual(visible(paths, run.receipt), { status: "accepted", observedAt: run.receipt.observed_at,
      candidateVersion: "0.4.19", rollbackVersion: "0.4.18", failure: null });
  });

  test(`[${name}] a local OC is stopped, checked on the new version and started again`, options, (context) => {
    const paths = fixture(context, { local: true });
    const run = apply(shell, paths, ["--allow-unsigned", "--custom-state-root"]);
    assert.equal(run.status, 0, run.log);
    assert.equal(run.receipt.status, "accepted");
    assert.equal(run.receipt.health.mode, "create");
    assert.equal(run.receipt.health.server_schema, "oc.server-info/1");
    assert.deepEqual(run.receipt.preserved.database.durable_regressions, []);
    assert.deepEqual(run.calls, [
      "runtime 0.4.18 status", "runtime 0.4.18 stop",
      "runtime 0.4.19 status", "runtime 0.4.19 start", "curl", "runtime 0.4.19 stop",
      "runtime 0.4.19 status", "runtime 0.4.19 start",
      `open -n ${paths.app} --args --updated --oc-state-root=${paths.state}`,
    ]);
  });

  test(`[${name}] a new version that fails its check is replaced by the previous one`, options, (context) => {
    const paths = fixture(context, { local: true, candidate: { behaviour: { started: "error" } } });
    const run = apply(shell, paths, ["--allow-unsigned"]);
    assert.equal(run.status, 2, run.log);
    assert.equal(run.installed, "0.4.18");
    assert.equal(run.receipt.status, "rolled-back");
    assert.match(run.receipt.failure, /did not pass its health check/);
    assert.equal(run.receipt.health.app_version, "0.4.18");
    assert.equal(run.receipt.preserved.ok, true);
    assert.equal(run.calls.at(-1), `open -n ${paths.app} --args --update-rolled-back`);
    assert.equal(run.calls.at(-2), "runtime 0.4.18 start", "the previous local OC is running again");
    assert.equal(visible(paths, run.receipt).status, "rolled-back");
  });

  test(`[${name}] the injected failure and a new version that damages kept data both roll back`, options, (context) => {
    const injected = fixture(context);
    const first = apply(shell, injected, ["--allow-unsigned", "--inject-post-install-health-failure"]);
    assert.equal(first.status, 2, first.log);
    assert.equal(first.installed, "0.4.18");
    assert.match(first.receipt.failure, /Injected/);

    const damaging = fixture(context, { candidate: { behaviour: { damage: ["status"] } } });
    const second = apply(shell, damaging, ["--allow-unsigned"]);
    assert.equal(second.installed, "0.4.18");
    // The previous application is back, but the sign-in the new one damaged is not: say so, do not claim a clean rollback.
    assert.equal(second.status, 1, second.log);
    assert.equal(second.receipt.status, "rollback-failed");
    assert.equal(second.receipt.preserved.checks.device_sessions_sha256, false);
    assert.equal(visible(damaging, second.receipt).status, "rollback-failed");
  });

  test(`[${name}] nothing is changed when the archive, its version or its signature is not the approved one`, options, (context) => {
    const cases = [
      [{}, ["--allow-unsigned"], { "--sha256": "0".repeat(64) }, /SHA-256/],
      [{ candidate: { version: "0.4.20" } }, ["--allow-unsigned"], {}, /version 0\.4\.20/],
      [{ candidate: { signature: "devid" } }, ["--allow-unsigned"], {}, /signature is DeveloperID:TEAM123456/],
      [{ candidate: { signature: "adhoc" } }, ["--team-id", "TEAM123456"], {}, /signature is AdHoc/],
      [{ candidate: { signature: "devid" } }, ["--team-id", "OTHERTEAM1"], {}, /signature is DeveloperID:TEAM123456/],
      [{ candidate: { signature: "devid-broken" } }, ["--team-id", "TEAM123456"], {}, /signature is Invalid/],
      [{ candidate: { signature: "devid-rejected" } }, ["--team-id", "TEAM123456"], {}, /signature is Rejected/],
      [{ installed: { behaviour: { fail: ["status"] } } }, ["--allow-unsigned"], {}, /could not be stopped safely/],
    ];
    for (const [shape, extra, overrides, expected] of cases) {
      const paths = fixture(context, shape);
      const run = apply(shell, paths, extra, overrides);
      assert.equal(run.status, 1, run.log);
      assert.equal(run.installed, "0.4.18");
      assert.equal(run.receipt.status, "failed");
      assert.match(run.receipt.failure, expected);
      assert.equal(run.receipt.preserved, null);
      assert.equal(run.calls.at(-1), `open -n ${paths.app} --args --update-failed`);
      assert.equal(visible(paths, run.receipt).status, "failed");
    }
  });

  test(`[${name}] a signed update of the expected team is accepted`, options, (context) => {
    const paths = fixture(context, { installed: { signature: "devid" }, candidate: { signature: "devid" } });
    const run = apply(shell, paths, ["--team-id", "TEAM123456"]);
    assert.equal(run.status, 0, run.log);
    assert.equal(run.receipt.candidate.signature, "DeveloperID:TEAM123456");
    assert.equal(run.receipt.rollback.signature, "DeveloperID:TEAM123456");
  });

  test(`[${name}] the swap waits until no process of the installed application is left`, options, (context) => {
    const paths = fixture(context);
    // Two looks find a helper of the application still running; the third finds none.
    fs.writeFileSync(path.join(paths.tools, "ps"), `#!/bin/sh
count=$(cat "${paths.root}/ps-count" 2>/dev/null || echo 0)
echo $((count + 1)) >"${paths.root}/ps-count"
echo "ps $count" >>"$OC_TEST_LOG"
[ "$count" -ge 2 ] || echo "  4242 ${paths.app}/Contents/Frameworks/OC Helper.app/Contents/MacOS/OC Helper"
echo "  4343 /Applications/Other.app/Contents/MacOS/Other"
echo "99999 /Volumes/Backup${paths.app}/Contents/MacOS/OC"
`, { mode: 0o755 });
    const run = apply(shell, paths, ["--allow-unsigned"]);
    assert.equal(run.status, 0, run.log);
    assert.deepEqual(run.calls.filter((call) => call.startsWith("ps")), ["ps 0", "ps 1", "ps 2"]);
    assert.equal(run.installed, "0.4.19");
  });

  test(`[${name}] an installed application the system will not let go is left as it was, and that is not called a rollback`, options, (context) => {
    const paths = fixture(context);
    // macOS can refuse to let an application be modified; stand in for that with a read-only folder.
    if (process.getuid?.() === 0) return context.skip("root ignores directory permissions");
    fs.chmodSync(paths.applications, 0o500);
    let run;
    try { run = apply(shell, paths, ["--allow-unsigned"]); }
    finally { fs.chmodSync(paths.applications, 0o700); }
    assert.equal(run.status, 1, run.log);
    assert.equal(run.installed, "0.4.18");
    assert.equal(run.receipt.status, "failed");
    assert.match(run.receipt.failure, /could not be moved aside/);
    assert.equal(run.calls.at(-1), `open -n ${paths.app} --args --update-failed`);
    assert.equal(visible(paths, run.receipt).status, "failed");
  });

  test(`[${name}] a Mac that is not in the state the client saw is told so, and OC is opened again`, options, (context) => {
    // By the time the script runs OC has quit; nothing may end silently.
    const noState = fixture(context);
    fs.rmSync(noState.state, { recursive: true });
    const first = apply(shell, noState, ["--allow-unsigned"]);
    assert.equal(first.status, 1, first.log);
    assert.equal(first.receipt.status, "failed");
    assert.match(first.receipt.failure, /state or profile directory does not exist/);
    assert.equal(first.calls.at(-1), `open -n ${noState.app} --args --update-failed`);
    assert.equal(first.installed, "0.4.18");

    // It is opened on the data directory it was using, not on the default one.
    const custom = fixture(context);
    fs.rmSync(custom.archive);
    const reopened = apply(shell, custom, ["--allow-unsigned", "--custom-state-root"]);
    assert.equal(reopened.calls.at(-1), `open -n ${custom.app} --args --update-failed --oc-state-root=${custom.state}`);

    // The swap is a rename; an application on another volume than its update files is not swapped.
    const elsewhere = fixture(context);
    fs.writeFileSync(path.join(elsewhere.tools, "stat"),
      '#!/bin/sh\ncase "$3" in *"My Applications"*) echo 11 ;; *) echo 22 ;; esac\n', { mode: 0o755 });
    const split = apply(shell, elsewhere, ["--allow-unsigned"]);
    assert.equal(split.status, 1, split.log);
    assert.match(split.receipt.failure, /different volumes/);
    assert.equal(split.installed, "0.4.18");
    assert.equal(split.calls.at(-1), `open -n ${elsewhere.app} --args --update-failed`);

    const noArchive = fixture(context);
    fs.rmSync(noArchive.archive);
    const second = apply(shell, noArchive, ["--allow-unsigned"]);
    assert.equal(second.status, 1, second.log);
    assert.match(second.receipt.failure, /archive is missing/);
    assert.equal(second.calls.at(-1), `open -n ${noArchive.app} --args --update-failed`);
    assert.equal(visible(noArchive, second.receipt).status, "failed");
  });

  test(`[${name}] an update interrupted after the swap puts the previous application back`, options, async (context) => {
    // Logging out ends every process of the session, this script and what it started included.
    const paths = fixture(context, { local: true, candidate: { behaviour: { slow: ["start"] } } });
    const child = spawn(shell[0], [...shell.slice(1), ...argumentsFor(paths, ["--allow-unsigned"])], {
      detached: true, stdio: "ignore", env: { PATH: process.env.PATH, HOME: os.homedir(), OC_TEST_LOG: paths.log },
    });
    const exited = new Promise((resolve) => child.once("exit", (code, signal) => resolve({ code, signal })));
    const calls = () => fs.readFileSync(paths.log, "utf8");
    for (let waited = 0; !calls().includes("runtime 0.4.19 start") && waited < 300; waited += 1) {
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    assert(calls().includes("runtime 0.4.19 start"), "the new application was never started");
    assert.equal(fs.readFileSync(path.join(paths.app, "Contents", "_version"), "utf8").trim(), "0.4.19", "the swap had happened");
    process.kill(-child.pid, "SIGTERM");
    const result = await exited;
    assert.equal(result.code, 1, JSON.stringify(result));
    assert.equal(fs.readFileSync(path.join(paths.app, "Contents", "_version"), "utf8").trim(), "0.4.18");
    const receipt = JSON.parse(fs.readFileSync(paths.receipt, "utf8"));
    // Its own status: nothing could be checked while the session was going down, and the receipt does not pretend otherwise.
    assert.equal(receipt.status, "interrupted");
    assert.match(receipt.failure, /interrupted/);
    assert.equal(receipt.health, null);
    assert.equal(receipt.preserved, null);
    // The person is told: this receipt is one the client shows.
    assert.deepEqual(visible(paths, receipt), { status: "interrupted", observedAt: receipt.observed_at,
      candidateVersion: "0.4.19", rollbackVersion: "0.4.18", failure: "The update was interrupted before it finished." });
    assert.equal(fs.existsSync(path.join(paths.transaction, "failed", "OC.app")), true, "the unfinished application is kept aside, not left in place");
  });

  test(`[${name}] an interruption before anything was moved is recorded as a failure that changed nothing`, options, async (context) => {
    // The installed application hangs on its first status, which is asked before the swap.
    const paths = fixture(context, { installed: { behaviour: { slowCall: 1 } } });
    const child = spawn(shell[0], [...shell.slice(1), ...argumentsFor(paths, ["--allow-unsigned"])], {
      detached: true, stdio: "ignore", env: { PATH: process.env.PATH, HOME: os.homedir(), OC_TEST_LOG: paths.log },
    });
    const exited = new Promise((resolve) => child.once("exit", (code) => resolve(code)));
    for (let waited = 0; !fs.readFileSync(paths.log, "utf8").includes("runtime 0.4.18 status") && waited < 300; waited += 1) {
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    process.kill(-child.pid, "SIGTERM");
    assert.equal(await exited, 1);
    assert.equal(fs.readFileSync(path.join(paths.app, "Contents", "_version"), "utf8").trim(), "0.4.18");
    const receipt = JSON.parse(fs.readFileSync(paths.receipt, "utf8"));
    assert.equal(receipt.status, "failed");
    assert.match(receipt.failure, /interrupted/);
  });

  test(`[${name}] an interruption while the previous application is being put back leaves it in place`, options, async (context) => {
    // The previous application answers its first status (before the swap) and hangs on its second (the check after it is back).
    const paths = fixture(context, { installed: { behaviour: { slowCall: 2 } } });
    const child = spawn(shell[0], [...shell.slice(1), ...argumentsFor(paths, ["--allow-unsigned", "--inject-post-install-health-failure"])], {
      detached: true, stdio: "ignore", env: { PATH: process.env.PATH, HOME: os.homedir(), OC_TEST_LOG: paths.log },
    });
    const exited = new Promise((resolve) => child.once("exit", (code, signal) => resolve({ code, signal })));
    const statusCalls = () => fs.readFileSync(paths.log, "utf8").split("\n").filter((line) => line === "runtime 0.4.18 status").length;
    for (let waited = 0; statusCalls() < 2 && waited < 300; waited += 1) await new Promise((resolve) => setTimeout(resolve, 100));
    assert.equal(statusCalls(), 2, "the restored application was never checked");
    process.kill(-child.pid, "SIGTERM");
    assert.equal((await exited).code, 1);
    assert.equal(fs.readFileSync(path.join(paths.app, "Contents", "_version"), "utf8").trim(), "0.4.18",
      "the restored application must not be moved aside by the interruption");
    const receipt = JSON.parse(fs.readFileSync(paths.receipt, "utf8"));
    assert.equal(receipt.status, "interrupted");
    assert.match(receipt.failure, /interrupted/);
    assert.equal(fs.readFileSync(path.join(paths.transaction, "failed", "OC.app", "Contents", "_version"), "utf8").trim(), "0.4.19");
  });

  test(`[${name}] unsafe arguments are refused before anything is read or written`, options, (context) => {
    const paths = fixture(context);
    for (const overrides of [
      { "--app": "relative/OC.app" }, { "--app": path.join(paths.applications, "Other.txt") },
      { "--state-root": os.homedir() }, { "--transaction": path.join(paths.root, "missing") },
      { "--sha256": "ABC" }, { "--expected-version": "0.4.19; rm -rf /" }, { "--parent-pid": "0" },
      { "--archive": `${paths.archive}"quoted` },
    ]) {
      const run = apply(shell, paths, ["--allow-unsigned"], overrides);
      assert.equal(run.status, 64, JSON.stringify(overrides));
      assert.equal(run.receipt, null);
      assert.equal(run.installed, "0.4.18");
    }
    // Without --allow-unsigned a team is required.
    assert.equal(apply(shell, paths).status, 64);
  });
}

test("the script asks for nothing that weakens the system's own checks", () => {
  const source = fs.readFileSync(script, "utf8");
  const code = source.split("\n").filter((line) => !line.trimStart().startsWith("#")).join("\n");
  assert.doesNotMatch(code, /xattr|quarantine|sudo|osascript|master-disable|spctl --add|chmod|chown/);
  assert.doesNotMatch(code, /\beval\b|curl[^\n]*\|\s*sh/);
  assert.equal((code.match(/"\$CURL"/g) || []).length, 1, "the only request is the local server-info probe");
  assert.match(code, /http:\/\/127\.0\.0\.1:8787\/v1\/server-info/);
  for (const contract of ["oc.mac-client-update/1", "rolled-back", "rollback-failed", "PRAGMA quick_check",
    "database_durable_rows", "--inject-post-install-health-failure", "--oc-state-root="]) {
    assert(source.includes(contract), `the macOS updater lost ${contract}`);
  }
  assert.equal(fs.statSync(script).mode & 0o111, 0o111, "the script is shipped executable");
});

test("the rehearsal helper runs the installed application's own script and is not shipped", () => {
  const helper = path.join(__dirname, "..", "scripts", "mac-update-rehearsal.sh");
  const source = fs.readFileSync(helper, "utf8");
  for (const shell of shells) assert.equal(spawnSync(shell[0], [...shell.slice(1), "-n", helper]).status, 0, shell.join(" "));
  assert.match(source, /script="\$app\/Contents\/Resources\/updates\/mac-apply-update\.sh"/);
  assert.match(source, /uname -s\)" = "Darwin"/);
  assert.doesNotMatch(source.split("\n").filter((line) => !line.startsWith("#")).join("\n"), /xattr|sudo|spctl|--tool-root/);
  const config = require("../electron-builder.config.cjs");
  const shipped = JSON.stringify([config.extraResources, config.mac.extraResources, config.files]);
  assert.equal(shipped.includes("mac-update-rehearsal"), false);
  // Off a Mac it refuses before touching anything.
  if (process.platform !== "darwin" && usable) {
    const run = spawnSync("sh", [helper, "/nonexistent/OC-0.0.1-mac-arm64.zip"], { encoding: "utf8" });
    assert.equal(run.status, 64);
    assert.match(run.stderr, /macOS only/);
  }
});
