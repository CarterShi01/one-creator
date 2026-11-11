#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { readInteractiveLabConfig } = require("../lib/interactive-acceptance.cjs");
const { nativeTarget } = require("../lib/public-acquisition.cjs");
const { assertUnlinkedPath } = require("../lib/path-integrity.cjs");

function required(name) {
  const value = process.env[name];
  if (!value) throw new Error(`Set ${name} for the interactive lab.`);
  return value;
}

function command(file, args) {
  const result = spawnSync(file, args, { encoding: "utf8", windowsHide: true, shell: false, timeout: 60_000 });
  assert(!result.error, `${file} failed to start: ${result.error?.message}`);
  assert.equal(result.status, 0, `${file} failed: ${(result.stderr || result.stdout).trim()}`);
  return result.stdout.trim();
}

function cleanDirectory(value) {
  assert(path.isAbsolute(value) && !value.split(/[\\/]/).some((segment) => segment === "." || segment === ".."),
    "Interactive browser download directory must be absolute and normalized.");
  const root = path.resolve(value);
  const details = fs.lstatSync(root);
  assert(details.isDirectory() && !details.isSymbolicLink(), "Interactive browser download directory is not owned.");
  assertUnlinkedPath(root, "Interactive browser download directory traverses a link.");
  assert.deepEqual(fs.readdirSync(root), [], "Interactive browser download directory is not empty.");
}

function checkWindows() {
  const script = `
    $ErrorActionPreference = 'Stop'
    $os = Get-CimInstance Win32_OperatingSystem
    $installed = $false
    foreach ($root in @('HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall','HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall','HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall')) {
      if (Test-Path -LiteralPath $root) {
        foreach ($key in Get-ChildItem -LiteralPath $root) {
          if ((Get-ItemProperty -LiteralPath $key.PSPath).DisplayName -eq 'OC') { $installed = $true }
        }
      }
    }
    [pscustomobject]@{
      caption = $os.Caption
      productType = $os.ProductType
      architecture = $os.OSArchitecture
      userInteractive = [Environment]::UserInteractive
      sessionName = [Environment]::GetEnvironmentVariable('SESSIONNAME')
      explorer = @(Get-Process explorer -ErrorAction SilentlyContinue).Count
      ocProcess = @(Get-Process OC -ErrorAction SilentlyContinue).Count
      installed = $installed
      scheme = Test-Path -LiteralPath 'HKCU:\\Software\\Classes\\contextoctopus\\shell\\open\\command'
    } | ConvertTo-Json -Compress
  `;
  const state = JSON.parse(command("powershell.exe", ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script]));
  assert.match(state.caption, /Windows 11/i, "Interactive Windows lane is not Windows 11 client.");
  assert.equal(state.productType, 1, "Interactive Windows lane is not a workstation OS.");
  assert.match(state.architecture, /64-bit/i);
  assert.equal(state.userInteractive, true, "Interactive Windows lane has no user-interactive session.");
  assert(state.explorer > 0, "Interactive Windows lane has no Explorer desktop.");
  assert(state.sessionName && !/^Services$/i.test(state.sessionName), "Interactive Windows runner is attached only to a service session.");
  assert.equal(state.ocProcess, 0, "Interactive Windows lane already runs OC.");
  assert.equal(state.installed, false, "Interactive Windows lane already has OC installed.");
  assert.equal(state.scheme, false, "Interactive Windows lane already owns the OC protocol handler.");
  command("winapp", ["--help"]);
}

function checkMac(target) {
  assert.match(command("/usr/bin/sw_vers", ["-productVersion"]), /^\d+\.\d+/, "Cannot identify macOS version.");
  const machine = command("/usr/bin/uname", ["-m"]);
  assert.equal(machine, target.endsWith(":arm64") ? "arm64" : "x86_64", "Interactive Mac architecture differs from its lane.");
  const consoleUser = command("/usr/bin/stat", ["-f", "%Su", "/dev/console"]);
  assert.equal(consoleUser, os.userInfo().username, "Self-hosted Mac runner is not in the active console user's session.");
  assert(!["root", "loginwindow"].includes(consoleUser), "Interactive Mac has no logged-in desktop user.");
  assert(!fs.existsSync("/Applications/OC.app"), "Interactive Mac already has OC.app installed.");
  const pgrep = spawnSync("/usr/bin/pgrep", ["-x", "OC"], { encoding: "utf8", shell: false });
  assert(!pgrep.error, `Cannot inspect Mac OC processes: ${pgrep.error?.message}`);
  assert.equal(pgrep.status, 1, pgrep.status === 0 ? "Interactive Mac already runs OC." : "Mac OC process inspection failed.");
  command("/usr/bin/xcodebuild", ["-version"]);
}

function main() {
  assert.equal(process.env.CI, "true", "Interactive lab guard requires CI=true.");
  assert.equal(process.env.OC_INTERACTIVE_LAB_CI, "human-visible-only",
    "Interactive lab guard requires OC_INTERACTIVE_LAB_CI=human-visible-only.");
  const target = nativeTarget();
  assert.equal(required("OC_PUBLIC_TARGET"), target, "Interactive runner architecture differs from its requested target.");
  const config = readInteractiveLabConfig(process.env.OC_INTERACTIVE_LAB_CONFIG || path.join(os.homedir(), ".oc-interactive-lab.json"), target);
  cleanDirectory(required("OC_INTERACTIVE_DOWNLOAD_DIR"));
  assert(!fs.existsSync(path.join(os.homedir(), ".oc")), "Interactive lab profile already contains ~/.oc.");
  if (process.platform === "win32") checkWindows();
  else checkMac(target);
  console.log(`PASS: ${config.machine_id} is a clean, interactive, dedicated ${target} lab.`);
}

try { main(); } catch (error) {
  console.error(`FAIL: interactive lab: ${error.message}`);
  process.exitCode = 1;
}
