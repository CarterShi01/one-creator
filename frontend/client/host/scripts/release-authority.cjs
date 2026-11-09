"use strict";

const assert = require("node:assert/strict");

const MASTER_REF = "refs/heads/master";

function releaseAuthority(env = process.env, { requireEphemeral = false } = {}) {
  if (env.OC_DESKTOP_RELEASE_AUTHORITY === "operator-owned") {
    assert.equal(env.OC_DESKTOP_SOURCE_REF, MASTER_REF,
      "Operator-owned desktop releases build only from master.");
    if (requireEphemeral) {
      assert.equal(env.OC_DESKTOP_EPHEMERAL_BUILD, "YES",
        "Operator-owned signed desktop builds require an explicitly disposable build machine.");
    }
    return { kind: "operator-owned", sourceRef: MASTER_REF, ephemeral: requireEphemeral };
  }
  assert.equal(env.GITHUB_ACTIONS, "true",
    "Signed desktop releases require GitHub Actions or explicit operator-owned release authority.");
  assert.equal(env.CI, "true", "GitHub-hosted signed desktop releases require CI=true.");
  assert.equal(env.GITHUB_REF, MASTER_REF, "Signed desktop releases build only from master.");
  return { kind: "github-actions", sourceRef: MASTER_REF, ephemeral: true };
}

module.exports = { MASTER_REF, releaseAuthority };
