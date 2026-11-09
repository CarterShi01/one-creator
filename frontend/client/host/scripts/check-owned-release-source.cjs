"use strict";

const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const path = require("node:path");
const { releaseAuthority } = require("./release-authority.cjs");

const repository = path.resolve(__dirname, "..", "..", "..", "..");

function runGit(root, args) {
  return execFileSync("git", ["-C", root, ...args], { encoding: "utf8" }).trim();
}

function checkOwnedReleaseSource(env = process.env, root = repository, git = runGit) {
  const authority = releaseAuthority(env, { requireEphemeral: true });
  assert.equal(authority.kind, "operator-owned", "Owned-source verification is only for operator-owned builds.");
  const expected = String(env.OC_DESKTOP_SOURCE_SHA || "");
  assert(/^[a-f0-9]{40}$/.test(expected), "Operator-owned desktop builds require an exact lowercase source SHA.");
  const actual = git(root, ["rev-parse", "HEAD"]);
  assert.equal(actual, expected, "Native builder source differs from the approved source SHA.");
  const status = git(root, ["status", "--porcelain=v1", "--untracked-files=all"]);
  assert.equal(status, "", "Operator-owned native release checkout must be clean before dependencies are restored.");
  let branch = "";
  try {
    branch = git(root, ["symbolic-ref", "--quiet", "HEAD"]);
  } catch (error) {
    if (error?.status !== 1) throw error;
  }
  assert(branch === "" || branch === "refs/heads/master",
    "Operator-owned native release checkout must be master or detached at the approved master SHA.");
  return { authority: authority.kind, sourceSha: actual, sourceRef: authority.sourceRef,
    checkout: branch || "detached" };
}

if (require.main === module) {
  try {
    const result = checkOwnedReleaseSource();
    console.log(`Owned native release source accepted at ${result.sourceSha} (${result.checkout}).`);
  } catch (error) {
    console.error(`FAIL: operator-owned native release source: ${error.message}`);
    process.exitCode = 1;
  }
}

module.exports = { checkOwnedReleaseSource };
