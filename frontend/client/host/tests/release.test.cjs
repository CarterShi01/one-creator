"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const releaseGate = require("../scripts/release-gate.cjs");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { verifierDirectory } = require("../scripts/seal-release-verifier.cjs");

const SIGNING_ENV = ["OC_WINDOWS_CERTIFICATE_SHA1", "WIN_CSC_LINK", "WIN_CSC_KEY_PASSWORD", "CSC_LINK",
  "CSC_KEY_PASSWORD", "OC_WINDOWS_RFC3161_TIMESTAMP_URL"];

function preserveEnvironment(names, action) {
  const previous = Object.fromEntries(names.map((name) => [name, process.env[name]]));
  try {
    for (const name of names) delete process.env[name];
    return action();
  } finally {
    for (const [name, value] of Object.entries(previous)) {
      if (value === undefined) delete process.env[name];
      else process.env[name] = value;
    }
  }
}

test("the effective installer configuration registers the OC scheme on both platforms", () => {
  const packageMetadata = require("../package.json");
  const config = require("../electron-builder.config.cjs");
  assert.deepEqual(config.protocols, [{ name: "Open OC", schemes: ["contextoctopus"] }]);
  assert.equal(Object.hasOwn(packageMetadata, "protocols"), false);
  assert.equal(packageMetadata.ocAppId, config.appId,
    "the packaged runtime must retain the same Windows app identity as the installer");
  const main = fs.readFileSync(path.join(__dirname, "..", "main.cjs"), "utf8");
  assert.doesNotMatch(main, /setAsDefaultProtocolClient/);
  assert.match(main, /setAppUserModelId\(packageMetadata\.ocAppId\)/);
  assert.doesNotMatch(main, /packageMetadata\.build/,
    "electron-builder removes build metadata from the packaged package.json");
  const nsis = fs.readFileSync(path.join(__dirname, "..", "installer", "lifecycle.nsh"), "utf8");
  assert.match(nsis, /!macro customInstall/);
  assert.match(nsis, /WriteRegStr SHCTX.*URL Protocol/);
  assert(nsis.includes('$APPDATA\\OC\\updates\\installed'));
  assert(nsis.includes('OC-${VERSION}-win-x64.exe'));
  assert(nsis.includes('" -- "%1"'));
  assert.match(nsis, /ReadRegStr \$R5 SHCTX/);
  assert.match(nsis, /\$\{If\} \$R5 ==/);
  assert(nsis.includes('$INSTDIR\\${APP_EXECUTABLE_FILENAME}" --prepare-uninstall'),
    "uninstall must enter through the installed, signed application");
  assert.doesNotMatch(nsis, /oc-runtime\.exe/,
    "uninstall must not reference a legacy executable absent from native bundles");
});

test("developer builds are not mislabeled as production releases", async () => {
  const previous = process.env.OC_DESKTOP_RELEASE;
  try {
    delete process.env.OC_DESKTOP_RELEASE;
    await releaseGate();
    process.env.OC_DESKTOP_RELEASE = "1";
    await preserveEnvironment(SIGNING_ENV, () => assert.rejects(
      releaseGate({ electronPlatformName: "win32" }), /Authenticode identity/));
  } finally {
    if (previous === undefined) delete process.env.OC_DESKTOP_RELEASE;
    else process.env.OC_DESKTOP_RELEASE = previous;
  }
});

test("native signing and macOS notarization are required in production configuration", () => {
  const previous = process.env.OC_DESKTOP_RELEASE;
  const configPath = require.resolve("../electron-builder.config.cjs");
  try {
    preserveEnvironment(SIGNING_ENV, () => {
      process.env.OC_DESKTOP_RELEASE = "1";
      process.env.OC_WINDOWS_CERTIFICATE_SHA1 = "ab".repeat(20);
      delete require.cache[configPath];
      const config = require(configPath);
      assert.equal(config.forceCodeSigning, true);
      assert.equal(config.mac.notarize, true);
      assert.equal(config.afterPack, undefined);
      assert.equal(config.mac.signIgnore, undefined);
    });
  } finally {
    delete require.cache[configPath];
    if (previous === undefined) delete process.env.OC_DESKTOP_RELEASE;
    else process.env.OC_DESKTOP_RELEASE = previous;
  }
});

test("production Windows config supports an exact certificate-store identity without a PKCS#12 secret", () => {
  const previous = process.env.OC_DESKTOP_RELEASE;
  const configPath = require.resolve("../electron-builder.config.cjs");
  try {
    preserveEnvironment(SIGNING_ENV, () => {
      process.env.OC_DESKTOP_RELEASE = "1";
      process.env.OC_WINDOWS_CERTIFICATE_SHA1 = "ab".repeat(20);
      process.env.OC_WINDOWS_RFC3161_TIMESTAMP_URL = "https://timestamp.example.test/rfc3161";
      delete require.cache[configPath];
      const config = require(configPath);
      assert.deepEqual(config.win.signtoolOptions, {
        certificateSha1: "AB".repeat(20),
        rfc3161TimeStampServer: "https://timestamp.example.test/rfc3161",
        signingHashAlgorithms: ["sha256"],
      });
    });
  } finally {
    delete require.cache[configPath];
    if (previous === undefined) delete process.env.OC_DESKTOP_RELEASE;
    else process.env.OC_DESKTOP_RELEASE = previous;
  }
});

test("Windows Field Lab upgrades are digest-bound, health-checked and automatically reversible", () => {
  const script = fs.readFileSync(path.join(__dirname, "..", "scripts", "windows-field-upgrade.ps1"), "utf8");
  for (const contract of [
    "SHA256]::Create", "Microsoft.PowerShell.Security.psd1", "Get-AuthenticodeSignature",
    "Installed OC Authenticode status", "local OC remained live after its stop request", "Invoke-RestMethod",
    "oc.server-info/1", "Assert-Preserved", "PRAGMA quick_check", "database_durable_rows",
    "Install-Nsis $rollback", "rolled-back", "rollback-failed",
  ]) assert(script.includes(contract), `Windows Field Lab steward lost ${contract}.`);
  assert.match(script, /SignatureStatus\]::Valid/);
  assert.match(script, /AllowUnsignedPrivateCandidate/);
  assert.match(script, /InjectPostInstallHealthFailure/);
  assert.doesNotMatch(script, /database_sha256/);
  assert.doesNotMatch(script, /Get-FileHash/);
  assert.doesNotMatch(script, /--prepare-uninstall/,
    "the Field Lab replacement must preserve rather than revoke the placement");
  assert.doesNotMatch(script, /Invoke-Expression|DownloadFile|Invoke-WebRequest/);
});

test("Windows Field Lab observations are local, bounded and credential-free", () => {
  const script = fs.readFileSync(path.join(__dirname, "..", "scripts", "windows-field-observe.ps1"), "utf8");
  for (const contract of [
    "oc.windows-field-observation/2", "client_mode", "state.json", "'create', 'join', 'unconfigured'",
    "PRAGMA quick_check", "oc.agent-setup/2",
    "streamable-http", "oauth-authorization-code-pkce", "ConvertTo-Json", "Move-Item",
    "oc.windows-field-upgrade/1", "UpgradeReceipt", "upgrade-receipt", "receipt_sha256",
  ]) assert(script.includes(contract), `Windows observation collector lost ${contract}.`);
  assert([...Buffer.from(script, "utf8")].every((byte) => byte < 128),
    "Windows PowerShell 5.1 collector must remain ASCII without relying on a BOM.");
  assert.match(script, /mode=ro/);
  assert.match(script, /Remove-Item -LiteralPath \$probe/);
  assert.doesNotMatch(script, /IsPathFullyQualified/);
  assert.doesNotMatch(script, /Invoke-Expression|Invoke-WebRequest|Start-BitsTransfer|Bearer\s|transcript/i);
  assert.match(script, /File-Digest \$receiptPath/);
  assert.match(script, /\$instanceId = \$null/);
  assert.match(script, /\$remoteUri\.Scheme -ne 'https'/);
  assert.match(script, /'rolled-back' \{ 'rolled-back' \}/);
  assert.match(script, /'rollback-failed'/);
  assert.match(script, /\$observationOk = \$healthy -and .*status -eq 'accepted'/);
  assert.match(script, /if \(-not \$observationOk\) \{ exit 2 \}/);
});

test("the user-facing Windows updater verifies exact native bytes before applying them", () => {
  const script = fs.readFileSync(path.join(__dirname, "..", "scripts", "windows-apply-update.ps1"), "utf8");
  for (const contract of [
    "SHA256]::Create", "Microsoft.PowerShell.Security.psd1", "Get-AuthenticodeSignature", "SignatureStatus]::Valid",
    "AllowUnsignedPrivateCandidate", "AllowUnsignedPrivateRollback", "NSIS installer exited",
    "oc.windows-client-update/2", "Assert-Preserved", "PRAGMA quick_check", "database_durable_rows",
    "Install-Nsis $rollback", "rolled-back", "rollback-failed", "InjectPostInstallHealthFailure",
    "if ($status.mode -eq 'create')", "ok = $true", "CustomStateRoot", "--oc-state-root=",
    "oc.windows-client-update-plan/1", "oc.windows-update-handoff/2", "Read-LaunchEvidence",
    "Write-Handoff", "local OC remained live after its stop request",
  ]) assert(script.includes(contract), `Windows client updater lost ${contract}.`);
  const handoff = script.indexOf("Write-Handoff", script.indexOf("$receipt ="));
  const verification = script.indexOf("$candidateSignature = Assert-Artifact", handoff);
  assert(handoff >= 0 && verification > handoff,
    "the worker must take over before slow installer hashing and signature verification");
  assert(script.indexOf("try {", handoff) < verification,
    "every failure after handoff must enter the recovery branch");
  assert.doesNotMatch(script, /--prepare-uninstall/,
    "an update must not revoke or clear the placement through uninstall semantics");
  assert.match(script, /if \(\$CustomStateRoot\)/,
    "only explicitly isolated installs may resume with --oc-state-root");
  assert.doesNotMatch(script, /database_sha256/);
  assert.doesNotMatch(script, /Invoke-Expression|Invoke-WebRequest|DownloadFile|Start-BitsTransfer/);
  const config = require("../package.json");
  assert(config.build.extraResources.some((resource) => resource.to === "updates/windows-apply-update.ps1"));
});

test("native quit owns its stop request while transactional update delegates stopping to its worker", () => {
  const main = fs.readFileSync(path.join(__dirname, "..", "main.cjs"), "utf8");
  assert.match(main, /buttons: \["取消", "继续后台运行", "停止本机运行并退出"\]/);
  assert.equal((main.match(/await invoke\("stop"\);/g) || []).length, 1,
    "after updater handoff the Client must have no fallible stop step before exit");
  assert.doesNotMatch(main, /invoke\("stop",\s*\{[^}]*confirmed/);
});

function writeRuntime(directory, manifest) {
  for (const part of ["python", "product", "facade", path.join("envs", "core")]) {
    fs.mkdirSync(path.join(directory, part), { recursive: true });
  }
  const library = Buffer.from("native product library");
  const sha256 = require("node:crypto").createHash("sha256").update(library).digest("hex");
  fs.writeFileSync(path.join(directory, "product", "_oc_native.so"), library);
  fs.writeFileSync(path.join(directory, "product", "product-protection.json"), JSON.stringify({
    schema: "contextoctopus.product-protection/1", library: { file: "_oc_native.so", sha256 },
  }));
  fs.writeFileSync(path.join(directory, "runtime.json"), JSON.stringify({
    schema: "contextoctopus.native-bundle/1", release_id: "1.2.3-abcdefabcdef",
    official_home: "https://oc.enjoyapier.cloud", web: true,
    protection: { library: { file: "_oc_native.so", sha256 } }, ...manifest,
  }));
}

function writeHosting(directory) {
  for (const part of ["bin", "python", "product", path.join("adapters", "claude-agent-acp", "dist")]) {
    fs.mkdirSync(path.join(directory, part), { recursive: true });
  }
  fs.writeFileSync(path.join(directory, "bin", "oc-hosting"), "#!/bin/sh\n", { mode: 0o755 });
  fs.writeFileSync(path.join(directory, "catalog.json"), JSON.stringify({ schema: "oc.agent-catalog/1", agents: [
    { id: "claude", hosting: { launch: { kind: "adapter", adapter: "claude-agent-acp" } } },
    { id: "opencode", hosting: { launch: { kind: "cli", command: ["opencode", "acp"] } } }, { id: "hermes", hosting: null }] }));
  fs.writeFileSync(path.join(directory, "adapters", "claude-agent-acp", "dist", "index.js"), "");
  fs.writeFileSync(path.join(directory, "adapters", "claude-agent-acp", "adapter.json"), JSON.stringify({
    schema: "oc.hosting-adapter/1", name: "claude-agent-acp", version: "1.2.3", entry: "dist/index.js" }));
  const library = Buffer.from("native hosting library");
  const sha256 = require("node:crypto").createHash("sha256").update(library).digest("hex");
  fs.writeFileSync(path.join(directory, "product", "_oc_native.so"), library);
  fs.writeFileSync(path.join(directory, "product", "product-protection.json"), JSON.stringify({
    schema: "contextoctopus.product-protection/1", library: { file: "_oc_native.so", sha256 },
    modules: { "oc_hosting/hosting.py": { tier: "native" } },
  }));
  fs.writeFileSync(path.join(directory, "runtime.json"), JSON.stringify({
    schema: "oc.hosting-native-bundle/1", source_revision: `abcdefabcdef${"0".repeat(28)}`,
    platform: "linux-x86_64", protection: { library: { file: "_oc_native.so", sha256 } },
    adapters: { "claude-agent-acp": "1.2.3" },
  }));
  fs.writeFileSync(path.join(directory, "hosting.json"), JSON.stringify({
    schema: "oc.client-hosting/1", file: "bin/oc-hosting", args: [], env: {},
  }));
}

test("the packaged runtime manifest is verified in place", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-verifier-seal-test-"));
  try {
    const directory = path.join(root, "runtime");
    writeRuntime(directory, {});
    assert.equal(releaseGate.verifyReleaseMetadata(directory).release_id, "1.2.3-abcdefabcdef");
    assert.equal(verifierDirectory({ electronPlatformName: "win32", appOutDir: root }),
      path.join(root, "resources", "runtime"));
    assert.equal(verifierDirectory({ electronPlatformName: "darwin", appOutDir: root }),
      path.join(root, "OC.app", "Contents", "Resources", "runtime"));
  } finally { fs.rmSync(root, { recursive: true }); }
});

test("a runtime that ships Python source or another library is not releasable", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-release-protection-test-"));
  try {
    const directory = path.join(root, "runtime");
    writeRuntime(directory, { protection: null });
    assert.throws(() => releaseGate.verifyReleaseMetadata(directory), /built protected/);
    writeRuntime(directory, {});
    fs.mkdirSync(path.join(directory, "product", "oc_app"));
    fs.writeFileSync(path.join(directory, "product", "oc_app", "leak.py"), "secret = 1\n");
    assert.throws(() => releaseGate.verifyReleaseMetadata(directory), /Python source was packaged/);
    fs.rmSync(path.join(directory, "product", "oc_app"), { recursive: true });
    assert.equal(releaseGate.verifyReleaseMetadata(directory).release_id, "1.2.3-abcdefabcdef");
    fs.appendFileSync(path.join(directory, "product", "_oc_native.so"), "patched");
    assert.throws(() => releaseGate.verifyReleaseMetadata(directory), /does not match its protection receipt/);
  } finally { fs.rmSync(root, { recursive: true }); }
});

test("an unapproved account origin or incomplete runtime is rejected", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-release-trust-test-"));
  try {
    const directory = path.join(root, "runtime");
    writeRuntime(directory, { official_home: "https://evil.example" });
    assert.throws(() => releaseGate.verifyReleaseMetadata(directory), /approved HTTPS account-service origin/);
    writeRuntime(directory, {});
    fs.rmSync(path.join(directory, "envs", "core"), { recursive: true });
    assert.throws(() => releaseGate.verifyReleaseMetadata(directory), /incomplete/);
  } finally { fs.rmSync(root, { recursive: true }); }
});

test("a staged hosting component is revision-bound, protected and source-free", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-hosting-release-test-"));
  try {
    const directory = path.join(root, "hosting");
    writeHosting(directory);
    const release = { release_id: "1.2.3-abcdefabcdef" };
    assert.equal(releaseGate.verifyHostingComponent(directory, release, "linux").platform, "linux-x86_64");

    const runtimePath = path.join(directory, "runtime.json");
    const runtime = JSON.parse(fs.readFileSync(runtimePath, "utf8"));
    fs.writeFileSync(runtimePath, JSON.stringify({ ...runtime, source_revision: "f".repeat(40) }));
    assert.throws(() => releaseGate.verifyHostingComponent(directory, release, "linux"), /bound to this release/);
    fs.writeFileSync(runtimePath, JSON.stringify({ ...runtime, platform: "windows-x86_64" }));
    assert.throws(() => releaseGate.verifyHostingComponent(directory, release, "linux"), /bound to this release/);
    fs.writeFileSync(runtimePath, JSON.stringify(runtime));

    fs.writeFileSync(path.join(directory, "product", "leak.py"), "secret = 1\n");
    assert.throws(() => releaseGate.verifyHostingComponent(directory, release, "linux"), /source was packaged/);
    fs.rmSync(path.join(directory, "product", "leak.py"));
    fs.appendFileSync(path.join(directory, "product", "_oc_native.so"), "changed");
    assert.throws(() => releaseGate.verifyHostingComponent(directory, release, "linux"), /does not match/);
  } finally { fs.rmSync(root, { recursive: true }); }
});

test("hosting carries every adapter its Agent directory launches, at the version it was built with", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-hosting-adapter-test-"));
  try {
    const directory = path.join(root, "hosting");
    writeHosting(directory);
    const release = { release_id: "1.2.3-abcdefabcdef" };
    assert.equal(releaseGate.verifyHostingComponent(directory, release, "linux", "linux-x86_64").platform, "linux-x86_64");
    assert.throws(() => releaseGate.verifyHostingComponent(directory, release, "linux", "linux-arm64"), /bound to this release/);
    const adapter = path.join(directory, "adapters", "claude-agent-acp", "adapter.json");
    const value = JSON.parse(fs.readFileSync(adapter, "utf8"));
    fs.writeFileSync(adapter, JSON.stringify({ ...value, version: "9.9.9" }));
    assert.throws(() => releaseGate.verifyHostingComponent(directory, release, "linux"), /pinned/);
    fs.writeFileSync(adapter, JSON.stringify({ ...value, entry: "../../escape.js" }));
    assert.throws(() => releaseGate.verifyHostingComponent(directory, release, "linux"), /unsafe path/);
    fs.rmSync(path.join(directory, "adapters"), { recursive: true });
    assert.throws(() => releaseGate.verifyHostingComponent(directory, release, "linux"), /incomplete: adapters/);
    fs.rmSync(path.join(directory, "catalog.json"));
    fs.mkdirSync(path.join(directory, "adapters"));
    assert.throws(() => releaseGate.verifyHostingComponent(directory, release, "linux"), /Agent directory/);
  } finally { fs.rmSync(root, { recursive: true }); }
});

test("every supported desktop target must carry hosting; others need not", () => {
  assert.equal(releaseGate.hostingTarget("win32", 1), "windows-x86_64");
  assert.equal(releaseGate.hostingTarget("darwin", "arm64"), "macos-arm64");
  assert.equal(releaseGate.hostingTarget("linux", 3), "linux-arm64");
  assert.equal(releaseGate.hostingTarget("linux", "x64"), "linux-x86_64");
  assert.equal(releaseGate.hostingTarget("darwin", "x64"), null);
  const gate = fs.readFileSync(path.join(__dirname, "..", "scripts", "release-gate.cjs"), "utf8");
  assert.match(gate, /requires the hosting component/);
  assert.doesNotMatch(gate, /optional until/);
});
