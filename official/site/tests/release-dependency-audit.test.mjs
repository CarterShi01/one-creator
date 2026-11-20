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
  assert.deepEqual(validateReleaseAudits(fixture()), { waived: true });
});

test("accepts a clean full audit without applying a stale waiver", () => {
  const input = fixture();
  input.fullAudit = {
    metadata: { vulnerabilities: { info: 0, low: 0, moderate: 0, high: 0, critical: 0, total: 0 } },
    vulnerabilities: {},
  };
  input.lockfile.packages["node_modules/picomatch"].integrity = "sha512-not-a-waived-artifact";
  input.now = new Date(BUILD_WAIVER.reviewDeadline);
  assert.deepEqual(validateReleaseAudits(input), { waived: false });
});

test("rejects a clean-shaped audit whose counts still report a vulnerability", () => {
  const input = fixture();
  input.fullAudit = {
    metadata: { vulnerabilities: { high: 1, critical: 0, total: 1 } },
    vulnerabilities: {},
  };
  assert.throws(() => validateReleaseAudits(input), /counts without vulnerability records/);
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
