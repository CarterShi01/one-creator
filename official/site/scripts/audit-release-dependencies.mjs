import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

export const BUILD_WAIVER = Object.freeze({
  advisorySource: 1247710,
  advisoryUrl: "https://github.com/advisories/GHSA-fc5q-39xc-vjpf",
  packageName: "picomatch",
  version: "4.0.7",
  integrity: "sha512-qcJu88Q2IWqJsDD529JKMdwGm/dvInW4HvQnRwiH9JtihJvzGOscDtHE3x1pBKeUOTysQ8kVmLnJ2kJu7yhcGA==",
  reviewDeadline: "2026-12-18T00:00:00.000Z",
  propagatedPackages: ["@vitejs/plugin-react", "fdir", "picomatch", "tinyglobby", "vite"],
});

function invariant(condition, message) {
  if (!condition) throw new Error(message);
}

function vulnerabilityCounts(audit) {
  return audit?.metadata?.vulnerabilities ?? {};
}

export function validateReleaseAudits({ productionAudit, fullAudit, lockfile, now = new Date() }) {
  const productionCounts = vulnerabilityCounts(productionAudit);
  invariant(
    Number(productionCounts.high ?? 0) === 0 && Number(productionCounts.critical ?? 0) === 0,
    "production dependency audit contains a high or critical vulnerability",
  );
  invariant(
    Object.keys(productionAudit?.vulnerabilities ?? {}).length === 0,
    "production dependency audit is no longer empty; review its runtime exposure before release",
  );

  const vulnerabilities = fullAudit?.vulnerabilities ?? {};
  const names = Object.keys(vulnerabilities).sort();
  const counts = vulnerabilityCounts(fullAudit);
  if (names.length === 0) {
    invariant(
      Number(counts.total ?? -1) === 0 &&
        Object.values(counts).every((count) => Number(count ?? 0) === 0),
      "full audit reports vulnerability counts without vulnerability records",
    );
    return { waived: false };
  }

  const installed = lockfile?.packages?.[`node_modules/${BUILD_WAIVER.packageName}`];
  invariant(installed?.dev === true, "waived picomatch package must remain build-only");
  invariant(installed?.version === BUILD_WAIVER.version, "waived picomatch version changed");
  invariant(installed?.integrity === BUILD_WAIVER.integrity, "waived picomatch artifact integrity changed");
  invariant(
    now.getTime() < Date.parse(BUILD_WAIVER.reviewDeadline),
    `temporary picomatch build-only waiver expired at ${BUILD_WAIVER.reviewDeadline}`,
  );

  invariant(
    JSON.stringify(names) === JSON.stringify(BUILD_WAIVER.propagatedPackages),
    `unexpected full-audit vulnerability set: ${names.join(", ") || "none"}`,
  );

  const advisoryObjects = [];
  for (const [name, vulnerability] of Object.entries(vulnerabilities)) {
    invariant(vulnerability?.severity === "high", `${name} changed severity or has malformed audit data`);
    for (const via of vulnerability.via ?? []) {
      if (typeof via === "string") {
        invariant(names.includes(via), `${name} reaches an unapproved vulnerability: ${via}`);
      } else {
        advisoryObjects.push(via);
      }
    }
  }
  invariant(advisoryObjects.length === 1, "expected exactly one root build-time advisory");
  const advisory = advisoryObjects[0];
  invariant(advisory.source === BUILD_WAIVER.advisorySource, "advisory source changed");
  invariant(advisory.name === BUILD_WAIVER.packageName, "advisory package changed");
  invariant(advisory.url === BUILD_WAIVER.advisoryUrl, "advisory URL changed");
  invariant(advisory.severity === "high", "advisory severity changed");

  invariant(Number(counts.critical ?? 0) === 0, "full audit contains a critical vulnerability");
  invariant(Number(counts.high ?? 0) === names.length, "full audit high-severity count changed");
  invariant(Number(counts.total ?? 0) === names.length, "full audit contains another severity");
  return { waived: true };
}

function runAudit(args) {
  const result = spawnSync("npm", ["audit", "--json", ...args], {
    cwd: root,
    encoding: "utf8",
    maxBuffer: 10 * 1024 * 1024,
  });
  invariant(result.error == null, `npm audit could not start: ${result.error?.message}`);
  invariant(result.stdout.trim(), `npm audit returned no JSON: ${result.stderr.trim()}`);
  try {
    return JSON.parse(result.stdout);
  } catch (error) {
    throw new Error(`npm audit returned invalid JSON: ${error.message}`);
  }
}

export function auditReleaseDependencies() {
  const lockfile = JSON.parse(readFileSync(resolve(root, "package-lock.json"), "utf8"));
  const productionAudit = runAudit(["--omit=dev"]);
  const fullAudit = runAudit([]);
  const result = validateReleaseAudits({ productionAudit, fullAudit, lockfile });
  console.log(result.waived
    ? `dependency audit passed: production has no vulnerabilities; ` +
      `${BUILD_WAIVER.advisoryUrl} is isolated to the pinned build toolchain until ${BUILD_WAIVER.reviewDeadline}`
    : "dependency audit passed: production and build toolchain have no vulnerabilities");
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    auditReleaseDependencies();
  } catch (error) {
    console.error(`release dependency audit failed: ${error.message}`);
    process.exitCode = 1;
  }
}
