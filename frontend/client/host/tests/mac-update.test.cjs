"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { UpdateError, parseRelease } = require("../lib/update.cjs");
const { DesktopUpdater } = require("../lib/desktop-updater.cjs");
const {
  MAC_RECEIPT_SCHEMA, MacDesktopUpdater, bundleOf, createDesktopUpdater, installIssue, macSignature, signatureIssue,
} = require("../lib/mac-updater.cjs");

const sha = (text) => createHash("sha256").update(text).digest("hex");

function release({ version = "0.4.19", scope = "all-desktop", channel = "dev-preview", macExtension = "zip" } = {}) {
  const signed = channel !== "dev-preview";
  const windows = { platform: "windows", arch: "x64", filename: `OC-${version}-win-x64.exe`, size: 7, sha256: sha("windows"),
    contentType: "application/vnd.microsoft.portable-executable", signing: signed ? "authenticode" : "unsigned", available: true };
  const mac = (arch) => ({ platform: "macos", arch, filename: `OC-${version}-mac-${arch}.${macExtension}`, size: 9,
    sha256: sha(`mac-${arch}`), contentType: macExtension === "zip" ? "application/zip" : "application/x-apple-diskimage",
    signing: signed ? "developer-id-notarized" : "unsigned", available: true });
  return { schemaVersion: 2, product: "OC", scope, version, channel,
    label: { "dev-preview": "DEV PREVIEW", "release-candidate": "RELEASE CANDIDATE", stable: "CURRENT RELEASE" }[channel],
    releaseNotes: ["Fixture."], artifacts: scope === "windows-first" ? [windows] : [windows, mac("arm64"), mac("x64")] };
}
const raw = (value) => Buffer.from(JSON.stringify(value));

test("one release manifest serves Windows and both Mac architectures, each taking its own installer", () => {
  const manifest = raw(release());
  const windows = parseRelease(manifest, { currentVersion: "0.4.18", platform: "win32", arch: "x64" });
  assert.equal(windows.artifact.url, "https://oc.enjoyapier.cloud/downloads/oc/0.4.19/OC-0.4.19-win-x64.exe");
  for (const arch of ["arm64", "x64"]) {
    const mac = parseRelease(manifest, { currentVersion: "0.4.18", platform: "darwin", arch });
    assert.equal(mac.artifact.url, `https://oc.enjoyapier.cloud/downloads/oc/0.4.19/OC-0.4.19-mac-${arch}.zip`);
    assert.equal(mac.artifact.sha256, sha(`mac-${arch}`));
    assert.equal(mac.updateAvailable, true);
  }
  assert.throws(() => parseRelease(manifest, { currentVersion: "0.4.18", platform: "linux", arch: "x64" }), /Windows x64/);
  assert.throws(() => parseRelease(manifest, { currentVersion: "0.4.18", platform: "win32", arch: "arm64" }), /Windows x64/);
});

test("a Windows-first release is still exactly what Windows accepted before, and tells a Mac there is nothing for it yet", () => {
  const manifest = raw(release({ scope: "windows-first" }));
  assert.equal(parseRelease(manifest, { currentVersion: "0.4.18", platform: "win32", arch: "x64" }).updateAvailable, true);
  assert.throws(() => parseRelease(manifest, { currentVersion: "0.4.18", platform: "darwin", arch: "arm64" }),
    (error) => error instanceof UpdateError && error.code === "platform_not_released");
  const extra = release({ scope: "windows-first" });
  extra.artifacts.push({ ...extra.artifacts[0] });
  assert.throws(() => parseRelease(raw(extra), { currentVersion: "0.4.18", platform: "win32", arch: "x64" }), /唯一的 Windows 安装包/);
});

test("a manifest that is wrong for any system is refused on every system", () => {
  const edits = [
    (value) => { value.scope = "everything"; },
    (value) => { value.artifacts.pop(); },
    (value) => { [value.artifacts[1], value.artifacts[2]] = [value.artifacts[2], value.artifacts[1]]; },
    (value) => { value.artifacts[1].filename = "OC-0.4.19-mac-arm64.pkg"; },
    (value) => { value.artifacts[1].filename = "../OC-0.4.19-mac-arm64.zip"; },
    (value) => { value.artifacts[1].contentType = "application/x-apple-diskimage"; },
    (value) => { value.artifacts[2].signing = "developer-id-notarized"; },
    (value) => { value.artifacts[2].signing = "authenticode"; },
    (value) => { value.artifacts[1].sha256 = "nope"; },
    (value) => { value.artifacts[1].size = 600 * 1024 * 1024; },
    (value) => { value.artifacts[1].extra = true; },
    (value) => { value.artifacts[0].signing = "authenticode"; },
  ];
  for (const edit of edits) {
    const value = release();
    edit(value);
    for (const [platform, arch] of [["win32", "x64"], ["darwin", "arm64"], ["darwin", "x64"]]) {
      assert.throws(() => parseRelease(raw(value), { currentVersion: "0.4.18", platform, arch }), UpdateError, edit.toString());
    }
  }
  // A signed channel needs the platform's own signing on every installer.
  const stable = release({ channel: "stable" });
  assert.equal(parseRelease(raw(stable), { currentVersion: "0.4.18", platform: "darwin", arch: "x64" }).artifact.signing, "developer-id-notarized");
  stable.artifacts[1].signing = "unsigned";
  assert.throws(() => parseRelease(raw(stable), { currentVersion: "0.4.18", platform: "win32", arch: "x64" }), /Mac 安装包/);
  // An installer marked unavailable blocks only the system it is for.
  const partial = release();
  partial.artifacts[1].available = false;
  assert.equal(parseRelease(raw(partial), { currentVersion: "0.4.18", platform: "win32", arch: "x64" }).updateAvailable, true);
  // On the Mac it is for, that is "nothing for you yet", not a corrupt manifest.
  assert.throws(() => parseRelease(raw(partial), { currentVersion: "0.4.18", platform: "darwin", arch: "arm64" }),
    (error) => error instanceof UpdateError && error.code === "platform_not_released");
  assert.equal(parseRelease(raw(partial), { currentVersion: "0.4.18", platform: "darwin", arch: "x64" }).updateAvailable, true);
  // Windows still refuses a manifest whose Windows installer is not there.
  const noWindows = release();
  noWindows.artifacts[0].available = false;
  assert.throws(() => parseRelease(raw(noWindows), { currentVersion: "0.4.18", platform: "win32", arch: "x64" }),
    (error) => error.code === "invalid_release" && /Windows 安装包元数据无效/.test(error.message));
  // The scope is a name, exactly; nothing that merely converts to one.
  for (const scope of [["windows-first"], ["all-desktop"], { toString: () => "windows-first" }, null, 1]) {
    const odd = release({ scope: "windows-first" });
    odd.scope = scope;
    assert.throws(() => parseRelease(raw(odd), { currentVersion: "0.4.18", platform: "win32", arch: "x64" }), /身份无效/);
  }
});

test("the installed application is found from its executable, and only a real bundle counts", () => {
  assert.equal(bundleOf("/Applications/OC.app/Contents/MacOS/OC"), "/Applications/OC.app");
  assert.equal(bundleOf("/Users/a b/Apps/OC.app/Contents/MacOS/OC"), "/Users/a b/Apps/OC.app");
  for (const value of ["/usr/local/bin/oc", "/Applications/OC.app/Contents/Resources/OC", "OC.app/Contents/MacOS/OC",
    "/Applications/OC/Contents/MacOS/OC", null, undefined]) assert.equal(bundleOf(value), null);
});

test("an installation that cannot replace itself says why, and nothing is worked around", () => {
  const writable = { access: () => {}, stat: () => ({ isDirectory: () => true, isSymbolicLink: () => false, uid: 501 }), uid: 501 };
  assert.equal(installIssue("/Applications/OC.app", writable), null);
  assert.match(installIssue(null, writable), /不是已安装/);
  assert.match(installIssue("/private/var/folders/x/T/AppTranslocation/ABC/d/OC.app", writable), /拖进「应用程序」/);
  assert.match(installIssue("/Volumes/OC 0.4.19/OC.app", writable), /磁盘映像/);
  assert.match(installIssue('/Applications/O"C.app', writable), /引号/);
  assert.match(installIssue("/Applications/OC.app", { ...writable, uid: 502 }), /管理员权限/);
  assert.match(installIssue("/Applications/OC.app", { ...writable, access: () => { throw new Error("EACCES"); } }), /管理员权限/);
  assert.match(installIssue("/Applications/OC.app", { ...writable,
    stat: () => ({ isDirectory: () => true, isSymbolicLink: () => true, uid: 501 }) }), /不是一个普通的应用/);
});

test("a signature is read the way the update script reads it", async () => {
  const tool = (answers) => async (file, args) => {
    const key = `${path.basename(file)} ${args[0]}`;
    const answer = answers[key];
    if (answer instanceof Error) throw answer;
    return answer ?? { stdout: "", stderr: "" };
  };
  const failure = (stderr) => Object.assign(new Error("exit 1"), { stderr });
  const developer = { stdout: "", stderr: "Executable=/x\nAuthority=Developer ID Application: Example (TEAM123456)\nTeamIdentifier=TEAM123456\n" };
  assert.equal(await macSignature("/x/OC.app", { run: tool({ "codesign -dv": failure("/x/OC.app: code object is not signed at all") }) }), "NotSigned");
  assert.equal(await macSignature("/x/OC.app", { run: tool({ "codesign -dv": failure("something else") }) }), "Invalid");
  assert.equal(await macSignature("/x/OC.app", { run: tool({ "codesign -dv": { stdout: "", stderr: "Signature=adhoc\nTeamIdentifier=not set\n" } }) }), "AdHoc");
  assert.equal(await macSignature("/x/OC.app", { run: tool({ "codesign -dv": developer }) }), "DeveloperID:TEAM123456");
  assert.equal(await macSignature("/x/OC.app", { run: tool({ "codesign -dv": developer, "codesign --verify": failure("") }) }), "Invalid");
  assert.equal(await macSignature("/x/OC.app", { run: tool({ "codesign -dv": developer, "spctl --assess": failure("") }) }), "Rejected");
  assert.equal(await macSignature("/x/OC.app", { run: tool({ "codesign -dv": { stdout: "", stderr: "TeamIdentifier=TEAM123456\n" } }) }), "Invalid");
});

test("the signature must fit the release channel and the application that is installed", () => {
  assert.equal(signatureIssue("AdHoc", "dev-preview", "AdHoc"), null);
  assert.equal(signatureIssue("NotSigned", "dev-preview", "NotSigned"), null);
  assert.match(signatureIssue("DeveloperID:TEAM123456", "dev-preview", "AdHoc"), /早期预览版/);
  assert.equal(signatureIssue("DeveloperID:TEAM123456", "stable", "DeveloperID:TEAM123456"), null);
  assert.equal(signatureIssue("DeveloperID:TEAM123456", "stable", "AdHoc"), null, "a preview may move to the signed release");
  assert.match(signatureIssue("DeveloperID:OTHERTEAM1", "stable", "DeveloperID:TEAM123456"), /签名方/);
  for (const state of ["AdHoc", "NotSigned", "Invalid", "Rejected"]) {
    assert.match(signatureIssue(state, "release-candidate", "DeveloperID:TEAM123456"), /签名或公证状态无效/);
  }
});

function installation(context) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "oc-mac-updater-")));
  context.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const bundle = path.join(root, "Applications", "OC.app");
  const resources = path.join(bundle, "Contents", "Resources");
  const userData = path.join(root, "profile");
  for (const directory of [path.join(bundle, "Contents", "MacOS"), path.join(resources, "runtime"),
    path.join(resources, "updates"), userData, path.join(root, "state")]) fs.mkdirSync(directory, { recursive: true });
  fs.writeFileSync(path.join(bundle, "Contents", "MacOS", "OC"), "stand-in");
  fs.writeFileSync(path.join(resources, "updates", "mac-apply-update.sh"), "#!/bin/sh\n# fixture\n");
  fs.writeFileSync(path.join(resources, "runtime", "runtime.json"), JSON.stringify({
    schema: "contextoctopus.native-bundle/1", release_id: "0.4.18-44075f66935c" }));
  return { root, bundle, resources, userData, stateRoot: path.join(root, "state"),
    executable: path.join(bundle, "Contents", "MacOS", "OC") };
}

function served(body = "mac-arm64") {
  return async () => new Response(body, { status: 200,
    headers: { "content-type": "application/zip", "content-length": String(body.length) } });
}

function updater(context, { channel = "dev-preview", inspect, signature = "AdHoc", packaged = true, version = "0.4.18" } = {}) {
  const place = installation(context);
  const instance = new MacDesktopUpdater({
    fetcher: served(), currentVersion: version, userData: place.userData, platform: "darwin", arch: "arm64",
    packaged, resourcesPath: place.resources, executablePath: place.executable,
    verifySignature: async () => signature,
    inspect: inspect ?? (async () => ({ version: "0.4.19", signature })),
  });
  const body = "mac-arm64";
  instance.state = { ...instance.state, phase: "available", availableVersion: "0.4.19", channel,
    artifact: { filename: "OC-0.4.19-mac-arm64.zip", size: body.length, sha256: sha(body), contentType: "application/zip",
      url: "https://oc.enjoyapier.cloud/downloads/oc/0.4.19/OC-0.4.19-mac-arm64.zip" } };
  return { place, instance };
}

test("the Mac updater is chosen on a Mac and nowhere else", (context) => {
  const place = installation(context);
  const options = { fetcher: async () => { throw new Error("unused"); }, currentVersion: "0.4.18", userData: place.userData };
  assert(createDesktopUpdater({ ...options, platform: "darwin", arch: "arm64" }) instanceof MacDesktopUpdater);
  const windows = createDesktopUpdater({ ...options, platform: "win32", arch: "x64" });
  assert.equal(windows.constructor, DesktopUpdater);
  assert.equal(windows.status().phase, "idle");
  assert.equal(createDesktopUpdater({ ...options, platform: "linux", arch: "x64" }).status().phase, "unsupported");
  assert.equal(createDesktopUpdater({ ...options, platform: "darwin", arch: "arm64" }).status().phase, "idle");
  assert.equal(createDesktopUpdater({ ...options, platform: "darwin", arch: "ia32" }).status().phase, "unsupported");
});

test("checking tells a Mac what it can do: nothing yet, install by hand, up to date, or upgrade here", async (context) => {
  const place = installation(context);
  const checked = async (manifest, { currentVersion = "0.4.18", installCheck = () => null } = {}) => {
    const instance = new MacDesktopUpdater({
      fetcher: served(), currentVersion, userData: place.userData, platform: "darwin", arch: "arm64",
      packaged: true, resourcesPath: place.resources, executablePath: place.executable, installCheck,
      // The signature of the manifest is update.cjs's own test; here the parsed manifest is what matters.
      readRelease: async (_fetcher, options) => ({ ...parseRelease(raw(manifest), options), manifestSha256: "a".repeat(64) }),
    });
    return instance.check();
  };
  const none = await checked(release({ scope: "windows-first" }));
  assert.equal(none.phase, "idle");
  assert.equal(none.error, null);
  assert.match(none.notice, /还没有 Mac 安装包/);
  assert.equal(none.availableVersion, null);

  const image = await checked(release({ macExtension: "dmg" }));
  assert.equal(image.phase, "idle");
  assert.match(image.notice, /从官网下载后手动安装/);

  const current = await checked(release(), { currentVersion: "0.4.19" });
  assert.equal(current.phase, "up-to-date");
  assert.equal(current.rollbackReady, true);
  assert.equal(current.notice, null);

  const available = await checked(release());
  assert.equal(available.phase, "available");
  assert.equal(available.availableVersion, "0.4.19");
  assert.equal(available.rollbackReady, true);
  assert.equal(Object.hasOwn(available, "artifact"), false, "the download address stays in the main process");

  const translocated = await checked(release(), { installCheck: () => "请先把 OC 拖进「应用程序」文件夹" });
  assert.equal(translocated.phase, "available");
  assert.equal(translocated.rollbackReady, false);
  assert.match(translocated.rollbackIssue, /应用程序/);

  const failing = new MacDesktopUpdater({
    fetcher: served(), currentVersion: "0.4.18", userData: place.userData, platform: "darwin", arch: "arm64",
    readRelease: async () => { throw new UpdateError("invalid_release_signature", "官网更新没有通过 OC 发布公钥验证。"); },
  });
  await assert.rejects(failing.check(), /公钥验证/);
  assert.equal(failing.status().phase, "error");
});

test("a downloaded archive must hold the announced version with a signature that fits", async (context) => {
  const good = updater(context);
  const state = await good.instance.download();
  assert.equal(state.phase, "downloaded");
  assert.equal(state.signature, "AdHoc");
  assert.equal(Object.hasOwn(state, "downloadedPath"), false);
  assert(fs.existsSync(path.join(good.place.userData, "updates", "0.4.19", "OC-0.4.19-mac-arm64.zip")));

  const wrongVersion = updater(context, { inspect: async () => ({ version: "0.4.20", signature: "AdHoc" }) });
  await assert.rejects(wrongVersion.instance.download(), /不是 0\.4\.19/);
  assert.equal(wrongVersion.instance.status().phase, "error");
  assert.equal(fs.existsSync(path.join(wrongVersion.place.userData, "updates", "0.4.19", "OC-0.4.19-mac-arm64.zip")), false,
    "a refused archive is not kept");

  // A tool failure is reported in the product's words, without the tool's own text or any local path.
  const unreadable = updater(context, { inspect: async () => { throw new Error("Command failed: /usr/bin/ditto -x -k /Users/someone/secret"); } });
  await assert.rejects(unreadable.instance.download());
  assert.equal(unreadable.instance.status().error, "更新包无法解开或检查，请重新下载。");
  const offline = updater(context);
  offline.instance.fetcher = async () => { throw new TypeError("fetch failed"); };
  await assert.rejects(offline.instance.download());
  assert.equal(offline.instance.status().error, "下载更新失败，请检查网络后重试。");

  const signedPreview = updater(context, { inspect: async () => ({ version: "0.4.19", signature: "DeveloperID:TEAM123456" }) });
  await assert.rejects(signedPreview.instance.download(), /早期预览版/);
  const unsignedStable = updater(context, { channel: "stable" });
  await assert.rejects(unsignedStable.instance.download(), /签名或公证状态无效/);
});

test("the install plan runs a copy of the script from outside the application, with exact arguments", async (context) => {
  const { place, instance } = updater(context);
  await instance.download();
  const receiptPath = path.join(place.userData, "updates", "last-update.json");
  const plan = await instance.installPlan({ resourcesPath: place.resources, stateRoot: place.stateRoot, parentPid: 4321, receiptPath });
  assert.equal(plan.file, "/bin/sh");
  assert.equal(plan.version, "0.4.19");
  const [script, ...args] = plan.args;
  const transaction = path.join(place.userData, "updates", "transactions", "0.4.18-to-0.4.19");
  assert.equal(script, path.join(transaction, "apply-update.sh"));
  assert.equal(script.startsWith(place.bundle), false);
  assert.equal(fs.readFileSync(script, "utf8"), "#!/bin/sh\n# fixture\n");
  assert.equal(fs.statSync(script).mode & 0o777, 0o700);
  const value = (name) => args[args.indexOf(name) + 1];
  assert.equal(value("--archive"), path.join(place.userData, "updates", "0.4.19", "OC-0.4.19-mac-arm64.zip"));
  assert.equal(value("--sha256"), sha("mac-arm64"));
  assert.equal(value("--expected-version"), "0.4.19");
  assert.equal(value("--rollback-version"), "0.4.18");
  assert.equal(value("--rollback-release"), "0.4.18-44075f66935c");
  assert.equal(value("--app"), place.bundle);
  assert.equal(value("--state-root"), place.stateRoot);
  assert.equal(value("--profile"), place.userData);
  assert.equal(value("--parent-pid"), "4321");
  assert.equal(value("--receipt"), receiptPath);
  assert.equal(value("--transaction"), transaction);
  assert(args.includes("--allow-unsigned"));
  for (const never of ["--tool-root", "--inject-post-install-health-failure", "--custom-state-root", "--team-id"]) {
    assert.equal(args.includes(never), false, never);
  }
  // A client that was never set up has no state directory; the plan leaves one for the script to read.
  const fresh = path.join(place.root, "never", "configured");
  await instance.installPlan({ resourcesPath: place.resources, stateRoot: fresh, parentPid: 1, receiptPath });
  assert.equal(fs.statSync(fresh).isDirectory(), true);
  const custom = await instance.installPlan({ resourcesPath: place.resources, stateRoot: place.stateRoot, parentPid: 1,
    receiptPath, customStateRoot: true });
  assert(custom.args.includes("--custom-state-root"));

  fs.appendFileSync(path.join(place.userData, "updates", "0.4.19", "OC-0.4.19-mac-arm64.zip"), "changed");
  await assert.rejects(instance.installPlan({ resourcesPath: place.resources, stateRoot: place.stateRoot, parentPid: 1, receiptPath }), /发生变化/);
  assert.equal(instance.status().phase, "error");
});

test("a signed channel passes the team it verified, and refuses a different or broken installed signature", async (context) => {
  const signed = updater(context, { channel: "stable", signature: "DeveloperID:TEAM123456" });
  await signed.instance.download();
  const receiptPath = path.join(signed.place.userData, "updates", "last-update.json");
  const plan = await signed.instance.installPlan({ resourcesPath: signed.place.resources, stateRoot: signed.place.stateRoot, parentPid: 1, receiptPath });
  assert.equal(plan.args[plan.args.indexOf("--team-id") + 1], "TEAM123456");
  assert.equal(plan.args.includes("--allow-unsigned"), false);

  const broken = updater(context);
  await broken.instance.download();
  broken.instance.verifySignature = async () => "Invalid";
  await assert.rejects(broken.instance.installPlan({ resourcesPath: broken.place.resources, stateRoot: broken.place.stateRoot, parentPid: 1,
    receiptPath: path.join(broken.place.userData, "updates", "last-update.json") }), /签名已损坏/);
});

test("no plan is made for an unpackaged build, a missing script, an unwritable location or a prerelease version", async (context) => {
  const args = (place) => ({ resourcesPath: place.resources, stateRoot: place.stateRoot, parentPid: 1,
    receiptPath: path.join(place.userData, "updates", "last-update.json") });
  const development = updater(context, { packaged: false });
  await development.instance.download();
  await assert.rejects(development.instance.installPlan(args(development.place)), /已安装的 Mac 客户端/);

  const missing = updater(context);
  await missing.instance.download();
  fs.rmSync(path.join(missing.place.resources, "updates", "mac-apply-update.sh"));
  await assert.rejects(missing.instance.installPlan(args(missing.place)), /更新组件缺失/);

  const locked = updater(context);
  await locked.instance.download();
  locked.instance.installCheck = () => "当前安装位置需要管理员权限，应用内不能升级。";
  await assert.rejects(locked.instance.installPlan(args(locked.place)), /管理员权限/);
  assert.deepEqual({ ...locked.instance.readBaseline() }, { ready: false, issue: "当前安装位置需要管理员权限，应用内不能升级。" });

  const elsewhere = updater(context);
  await elsewhere.instance.download();
  elsewhere.instance.volumeCheck = () => false;
  await assert.rejects(elsewhere.instance.installPlan(args(elsewhere.place)), /不在同一个磁盘上/);
  const { sameVolume } = require("../lib/mac-updater.cjs");
  assert.equal(sameVolume("/a", "/b", { stat: (file) => ({ dev: file === "/a" ? 1 : 2 }) }), false);
  assert.equal(sameVolume("/a", "/b", { stat: () => ({ dev: 7 }) }), true);
  assert.equal(sameVolume("/a", "/missing", { stat: () => { throw new Error("ENOENT"); } }), false);

  // Whatever the script would refuse after OC has quit is refused here, before it quits.
  const linkedReceipt = updater(context);
  await linkedReceipt.instance.download();
  const receipt = path.join(linkedReceipt.place.userData, "updates", "last-update.json");
  fs.symlinkSync(path.join(linkedReceipt.place.root, "elsewhere.json"), receipt);
  await assert.rejects(linkedReceipt.instance.installPlan(args(linkedReceipt.place)), /不是普通文件夹/);
  const linkedTransaction = updater(context);
  await linkedTransaction.instance.download();
  const transactions = path.join(linkedTransaction.place.userData, "updates", "transactions");
  fs.mkdirSync(transactions, { recursive: true });
  fs.mkdirSync(path.join(linkedTransaction.place.root, "real-transaction"));
  fs.symlinkSync(path.join(linkedTransaction.place.root, "real-transaction"), path.join(transactions, "0.4.18-to-0.4.19"));
  await assert.rejects(linkedTransaction.instance.installPlan(args(linkedTransaction.place)), /不是普通文件夹/);

  const prerelease = updater(context, { version: "0.4.18-rc.1" });
  await prerelease.instance.download();
  await assert.rejects(prerelease.instance.installPlan(args(prerelease.place)), /预发布后缀/);
});

test("the Mac receipt is read with the Mac schema and a Windows receipt is not mistaken for it", (context) => {
  const place = installation(context);
  fs.mkdirSync(path.join(place.userData, "updates"), { recursive: true });
  const receipt = { schema: MAC_RECEIPT_SCHEMA, observed_at: "2026-11-20T08:00:00Z", status: "rolled-back",
    candidate: { app_version: "0.4.19" }, rollback: { app_version: "0.4.18" },
    preserved: { ok: true }, health: { ok: true }, failure: "The new application did not pass its health check." };
  fs.writeFileSync(path.join(place.userData, "updates", "last-update.json"), JSON.stringify(receipt));
  const options = { fetcher: async () => { throw new Error("unused"); }, currentVersion: "0.4.18", userData: place.userData, arch: "arm64" };
  assert.equal(new MacDesktopUpdater({ ...options, platform: "darwin" }).status().lastUpdate.status, "rolled-back");
  assert.equal(new DesktopUpdater({ ...options, platform: "win32", arch: "x64" }).status().lastUpdate, null);
  fs.writeFileSync(path.join(place.userData, "updates", "last-update.json"), JSON.stringify({ ...receipt, schema: "oc.windows-client-update/2" }));
  assert.equal(new MacDesktopUpdater({ ...options, platform: "darwin" }).status().lastUpdate, null);
  // An interrupted update carries no health and no preservation result, and is still shown; only macOS has it.
  const interrupted = { ...receipt, status: "interrupted", preserved: null, health: null, failure: "The update was interrupted before it finished." };
  fs.writeFileSync(path.join(place.userData, "updates", "last-update.json"), JSON.stringify(interrupted));
  assert.equal(new MacDesktopUpdater({ ...options, platform: "darwin" }).status().lastUpdate.status, "interrupted");
  fs.writeFileSync(path.join(place.userData, "updates", "last-update.json"), JSON.stringify({ ...interrupted, schema: "oc.windows-client-update/2" }));
  assert.equal(new DesktopUpdater({ ...options, platform: "win32", arch: "x64" }).status().lastUpdate, null);
});

test("the packaged Mac application carries its own update script and the main process plans by platform", () => {
  const config = require("../electron-builder.config.cjs");
  assert.deepEqual(config.mac.extraResources, [{ from: "scripts/mac-apply-update.sh", to: "updates/mac-apply-update.sh" }]);
  assert(config.extraResources.some((resource) => resource.to === "updates/windows-apply-update.ps1"),
    "the Windows package keeps its script where it was");
  const main = fs.readFileSync(path.join(__dirname, "..", "main.cjs"), "utf8");
  assert.match(main, /const desktopUpdater = createDesktopUpdater\(\{/);
  assert.match(main, /customStateRoot: data\.custom/);
  // A preview build checks the transactional updater at start; a stable build schedules electron-updater instead.
  assert.match(main, /if \(appUpdates\.channel\(\) !== "stable" && desktopUpdater\.status\(\)\.phase !== "unsupported"\) \{\n\s+void desktopUpdater\.check\(\)/);
});
