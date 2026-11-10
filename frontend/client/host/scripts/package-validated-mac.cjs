"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const baseline = {
  revision: "06864dd9ad688b81b000683c800621be9186f975",
  run: "42246580152",
  archives: {
    x64: { name: "OC-0.2.0-mac-x64.zip", sha256: "eb86a068e20ed4f6ba2d17c2b924ed893c44ef06e86b0d58255a28ebe5c5b3ef" },
    arm64: { name: "OC-0.2.0-mac-arm64.zip", sha256: "5ba9b390ebd96ae7c9f662b4eba689539f40b943e2feb0b393bc47f711c0d449" },
  },
};
const nativeSources = [
  "desktop/runtime.py", "desktop/bundle_check.py", "desktop/build_runtime.py",
  "desktop/requirements-build.txt", "frontend/client/host/scripts/build-runtime.cjs",
  "frontend/client/host/scripts/package-notices.py", "frontend/client/host/assets",
  "distribution", "deployment", "hands/adapters",
];
const applicationFiles = [
  "main.cjs", "preload.cjs", "lib", "app", "assets", "scripts", "installer",
];
const digest = (bytes) => createHash("sha256").update(bytes).digest("hex");
function command(program, args, cwd) {
  const result = spawnSync(program, args, { cwd, encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${program} failed: ${result.stderr || result.stdout}`);
  return result.stdout.trim();
}

function treeManifest(directory, nativeOnly = false) {
  const manifest = {};
  const walk = (current, relative = "") => {
    for (const name of fs.readdirSync(current).sort()) {
      const file = path.join(current, name);
      const key = relative ? `${relative}/${name}` : name;
      const stat = fs.lstatSync(file);
      if (stat.isSymbolicLink()) {
        const target = fs.readlinkSync(file);
        const resolved = path.resolve(path.dirname(file), target);
        if (!resolved.startsWith(`${path.resolve(directory)}${path.sep}`)) throw new Error("Native link escaped the bundle");
        if (!nativeOnly) manifest[key] = { link: target, mode: stat.mode & 0o777 };
      } else if (stat.isDirectory()) walk(file, key);
      else if (stat.isFile()) {
        const bytes = fs.readFileSync(file);
        const magic = bytes.subarray(0, 4).toString("hex");
        if (!nativeOnly || ["cffaedfe", "cefaedfe", "feedface", "feedfacf", "cafebabe", "bebafeca"].includes(magic)) {
          manifest[key] = { sha256: digest(bytes), mode: stat.mode & 0o777 };
        }
      } else throw new Error("Unsupported native bundle entry");
    }
  };
  walk(directory);
  return manifest;
}

function assertArchitecture(executable, arch) {
  const bytes = fs.readFileSync(executable);
  assert.equal(bytes.subarray(0, 4).toString("hex"), "cffaedfe", "Expected a thin 64-bit Mach-O executable");
  assert.equal(bytes.readUInt32LE(4), arch === "x64" ? 0x01000007 : 0x0100000c, "Wrong native CPU architecture");
}

async function main(args) {
  if (process.env.OC_DESKTOP_RELEASE === "1") throw new Error("Resource reuse is only for unsigned developer previews");
  if (process.platform !== "linux") throw new Error("Use the documented isolated POSIX packaging environment");
  const [arch, archiveInput, outputInput, sourceInput] = args;
  if (args.length !== 4 || !baseline.archives[arch]) throw new Error("Usage: package-validated-mac <x64|arm64> <baseline.zip> <output> <source-repository>");
  const archive = path.resolve(archiveInput);
  const output = path.resolve(outputInput);
  const source = fs.realpathSync(sourceInput);
  const descriptor = baseline.archives[arch];
  assert.equal(path.basename(archive), descriptor.name);
  assert.equal(digest(fs.readFileSync(archive)), descriptor.sha256, "Unapproved native baseline archive");
  assert.equal(command("git", ["-c", "core.autocrlf=true", "diff", "--name-only", baseline.revision, "--", ...nativeSources], source), "", "Native sources changed; rebuild on a Mac");
  assert.equal(command("git", ["ls-files", "--others", "--exclude-standard", "--", ...nativeSources], source), "", "Untracked native inputs require native acceptance");
  assert.equal(command("git", ["-c", "core.autocrlf=true", "diff", "--name-only", "HEAD", "--", "desktop", "frontend/client"], source), "", "Commit application resources before packaging");
  assert.equal(command("git", ["ls-files", "--others", "--exclude-standard", "--", "desktop", "frontend/client"], source), "", "Commit new application resources before packaging");
  const metadata = JSON.parse(fs.readFileSync(path.join(source, "frontend", "client", "host", "package.json"), "utf8"));
  assert.equal(Object.keys(metadata.dependencies || {}).length, 0, "New application dependencies require native acceptance");
  const config = require(path.join(source, "frontend", "client", "host", "electron-builder.config.cjs"));
  assert.deepEqual(config.protocols, [{ name: "Open OC", schemes: ["contextoctopus"] }]);
  fs.mkdirSync(output, { recursive: true });
  const artifact = path.join(output, `OC-${metadata.version}-mac-${arch}.zip`);
  assert.equal(fs.existsSync(artifact), false, "Never replace an existing release artifact");
  const scratch = fs.mkdtempSync(path.join(os.tmpdir(), "oc-mac-resources-"));
  const previous = process.cwd();
  try {
    const native = path.join(scratch, "native");
    fs.mkdirSync(native);
    command("unzip", ["-q", archive, "-d", native], scratch);
    const contents = path.join(native, "OC.app", "Contents");
    const runtime = path.join(contents, "Resources", "runtime");
    assertArchitecture(path.join(contents, "MacOS", "OC"), arch);
    assertArchitecture(path.join(runtime, "python", "bin", "python3"), arch);
    const expectedRuntime = treeManifest(runtime);
    const expectedNative = treeManifest(contents, true);
    assert(Object.keys(expectedNative).length > 5, "Native inventory is incomplete");
    // A custom distribution otherwise retains its old application archive.
    fs.unlinkSync(path.join(contents, "Resources", "app.asar"));
    const stage = path.join(scratch, "project");
    fs.mkdirSync(stage);
    for (const name of applicationFiles) {
      fs.cpSync(path.join(source, "frontend", "client", "host", name), path.join(stage, name), { recursive: true });
    }
    const application = { ...metadata };
    delete application.build;
    fs.writeFileSync(path.join(stage, "package.json"), JSON.stringify(application, null, 2));
    fs.symlinkSync(path.resolve(__dirname, "..", "node_modules"), path.join(stage, "node_modules"), "dir");
    const { build, Platform, Arch } = require("electron-builder");
    process.chdir(stage);
    const buildOutput = path.join(scratch, "output");
    await build({
      projectDir: stage,
      targets: Platform.MAC.createTarget("zip", arch === "x64" ? Arch.x64 : Arch.arm64),
      config: {
        ...config, electronDist: native,
        // The framework name must stay "electron" for ASAR/integrity handling.
        electronBranding: { projectName: "electron", productName: "OC" },
        extraResources: [], directories: { output: buildOutput },
        mac: { ...config.mac, target: ["zip"], identity: null, icon: path.join(contents, "Resources", "icon.icns") },
      },
      publish: "never",
    });
    const current = path.join(buildOutput, arch === "x64" ? "mac" : "mac-arm64", "OC.app", "Contents");
    assert.deepEqual(treeManifest(path.join(current, "Resources", "runtime")), expectedRuntime, "Frozen runtime bytes, links or modes changed");
    assert.deepEqual(treeManifest(current, true), expectedNative, "Native executable bytes or modes changed");
    const info = JSON.parse(command("python3", ["-c", "import json,plistlib,sys; print(json.dumps(plistlib.load(open(sys.argv[1],'rb'))))", path.join(current, "Info.plist")], stage));
    assert.equal(info.CFBundleShortVersionString, metadata.version);
    assert(info.CFBundleURLTypes.some((item) => item.CFBundleURLSchemes.includes("contextoctopus")));
    const asar = require("@electron/asar");
    const asarPath = path.join(current, "Resources", "app.asar");
    for (const file of ["main.cjs", "preload.cjs", "lib/policy.cjs", "lib/app-link.cjs", "lib/app-protocol.cjs", "lib/api-proxy.cjs", "lib/open-path.cjs", "lib/device-auth.cjs", "lib/credential-store.cjs"]) {
      assert.deepEqual(asar.extractFile(asarPath, file), fs.readFileSync(path.join(source, "frontend", "client", "host", file)), `Stale application resource: ${file}`);
    }
    const packed = JSON.parse(asar.extractFile(asarPath, "package.json").toString("utf8"));
    assert.equal(packed.version, metadata.version);
    assert.equal(packed.ocOfficialHome, metadata.ocOfficialHome);
    assert.equal(info.ElectronAsarIntegrity["Resources/app.asar"].hash, digest(asar.getRawHeader(asarPath).headerString));
    const built = path.join(buildOutput, path.basename(artifact));
    command("python3", ["-c", "import stat,sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None; e=z.getinfo('OC.app/Contents/MacOS/OC'); assert (e.external_attr>>16)&stat.S_IXUSR; links=[i for i in z.infolist() if stat.S_ISLNK(i.external_attr>>16)]; assert len(links)>5; print(len(links))", built], stage);
    fs.copyFileSync(built, artifact, fs.constants.COPYFILE_EXCL);
    const report = {
      version: metadata.version, arch, filename: path.basename(artifact), size: fs.statSync(artifact).size,
      sha256: digest(fs.readFileSync(artifact)), signing: "unsigned", packaging: "validated-native-resource-reuse",
      nativeSourceRevision: baseline.revision, nativeAcceptanceRun: baseline.run,
      baselineArchiveSha256: descriptor.sha256, sourceRevision: command("git", ["rev-parse", "HEAD"], source),
      sourceDirty: false,
      nativeExecutablesUnchanged: Object.keys(expectedNative).length,
      frozenRuntimeUnchanged: Object.keys(expectedRuntime).length,
      freshMacExecution: false,
    };
    fs.writeFileSync(`${artifact}.provenance.json`, JSON.stringify(report, null, 2) + "\n");
    console.log(JSON.stringify(report));
  } finally {
    process.chdir(previous);
    fs.rmSync(scratch, { recursive: true, force: true });
  }
}

module.exports = { treeManifest, assertArchitecture, baseline };
if (require.main === module) main(process.argv.slice(2)).catch((error) => { console.error(error); process.exitCode = 1; });
