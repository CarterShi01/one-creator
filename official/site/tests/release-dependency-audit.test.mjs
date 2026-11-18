import assert from "node:assert/strict";
import test from "node:test";
import {
  BUILD_WAIVER,
  validateReleaseAudits,
} from "../scripts/audit-release-dependencies.mjs";

function fixture() {
  const names = BUILD_WAIVER.propagatedPackages;
  const vulnerabilities = Object.fromEntries(names.map((name) => [name, {
    severity: "high",
    via: name === "picomatch" ? [{
      source: BUILD_WAIVER.advisorySource,
      name: BUILD_WAIVER.packageName,
      url: BUILD_WAIVER.advisoryUrl,
      severity: "high",
    }] : ["picomatch"],
  }]));
  return {
    productionAudit: {
      metadata: { vulnerabilities: { high: 0, critical: 0, total: 0 } },
      vulnerabilities: {},
    },
    fullAudit: {
      metadata: { vulnerabilities: { high: names.length, critical: 0, total: names.length } },
      vulnerabilities,
    },
    lockfile: { packages: { "node_modules/picomatch": {
      dev: true,
      version: BUILD_WAIVER.version,
      integrity: BUILD_WAIVER.integrity,
    } } },
    now: new Date("2026-11-18T00:00:00.000Z"),
  };
}

test("accepts only the pinned build-only picomatch advisory", () => {
  assert.doesNotThrow(() => validateReleaseAudits(fixture()));
});

test("rejects runtime vulnerabilities", () => {
  const input = fixture();
  input.productionAudit.metadata.vulnerabilities.high = 1;
  assert.throws(() => validateReleaseAudits(input), /production dependency audit/);
});

test("rejects a changed artifact or another advisory", () => {
  const artifact = fixture();
  artifact.lockfile.packages["node_modules/picomatch"].integrity = "sha512-changed";
  assert.throws(() => validateReleaseAudits(artifact), /artifact integrity changed/);

  const advisory = fixture();
  advisory.fullAudit.vulnerabilities.other = { severity: "high", via: ["picomatch"] };
  assert.throws(() => validateReleaseAudits(advisory), /unexpected full-audit vulnerability set/);
});

test("forces a fresh review after the temporary deadline", () => {
  const input = fixture();
  input.now = new Date(BUILD_WAIVER.reviewDeadline);
  assert.throws(() => validateReleaseAudits(input), /waiver expired/);
});
