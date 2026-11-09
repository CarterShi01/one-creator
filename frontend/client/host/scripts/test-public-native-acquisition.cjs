"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const {
  assertVersionCoherent, candidateCoordinates, digest, nativeTarget, releaseDescriptorFile, verifyAcquiredArtifact,
} = require("../lib/public-acquisition.cjs");

const desktop = path.resolve(__dirname, "..");
const repository = path.resolve(desktop, "..", "..", "..");

function required(name) {
  const value = process.env[name];
  if (!value) throw new Error(`Set ${name} for public native acquisition.`);
  return value;
}

async function main() {
  if (process.env.CI !== "true" || process.env.OC_DESKTOP_LIFECYCLE_CI !== "ephemeral-only" ||
      process.env.OC_PUBLIC_NATIVE_CI !== "ephemeral-only") {
    throw new Error("Public native acquisition runs only in an explicitly disposable CI machine/profile.");
  }
  const requireSignedValue = process.env.OC_PUBLIC_NATIVE_REQUIRE_SIGNED ?? "1";
  if (!["0", "1"].includes(requireSignedValue)) throw new Error("OC_PUBLIC_NATIVE_REQUIRE_SIGNED must be 0 or 1.");
  const requireSigned = requireSignedValue === "1";
  const target = nativeTarget();
  if (required("OC_PUBLIC_TARGET") !== target) throw new Error(`Runner ${target} does not match OC_PUBLIC_TARGET.`);
  const artifactDirectory = path.resolve(required("OC_PUBLIC_ACQUISITION_ARTIFACT_DIR"));
  const acquisitionOutput = path.resolve(required("OC_PUBLIC_ACQUISITION_OUTPUT"));
  const nativeOutput = path.resolve(process.env.OC_PUBLIC_NATIVE_OUTPUT || path.join(desktop, "test-results", "public-native"));
  fs.mkdirSync(nativeOutput, { recursive: true });
  const [platform, arch] = target.split(":");
  const descriptor = releaseDescriptorFile(required("OC_PUBLIC_RELEASE_DESCRIPTOR"));
  const release = JSON.parse(fs.readFileSync(descriptor, "utf8"));
  const candidate = candidateCoordinates({
    sourceSha: required("OC_PUBLIC_CANDIDATE_SOURCE_SHA"),
    runId: required("OC_PUBLIC_CANDIDATE_RUN_ID"),
    version: required("OC_PUBLIC_CANDIDATE_VERSION"),
  }, release.version);
  const output = path.join(nativeOutput, `${platform}-${arch}.json`);
  if (fs.existsSync(output)) throw new Error(`Refusing to overwrite prior native evidence: ${output}`);
  const evidence = {
    schema: "oc.public-native-acquisition/1",
    observed_at: new Date().toISOString(), target,
    source_version: require(path.join(desktop, "package.json")).version,
    require_signed: requireSigned, candidate: { ...candidate, descriptor_sha256: digest(descriptor) }, status: "failed",
  };
  try {
    const contract = await import(pathToFileURL(path.join(repository, "official", "site", "src", "release-contract.js")));
    contract.validateReleaseDescriptor(release);
    assertVersionCoherent(release.version, evidence.source_version);
    const receipt = JSON.parse(fs.readFileSync(path.join(acquisitionOutput, `${platform}-${arch}.json`), "utf8"));
    const acquired = verifyAcquiredArtifact({ release, receipt, artifactDirectory, requireSigned });
    const runner = process.platform === "win32"
      ? require("../lifecycle-tests/public-windows.cjs").runPublicWindowsArtifact
      : require("../lifecycle-tests/public-macos.cjs").runPublicMacArtifact;
    const lifecycle = await runner(acquired.file, { requireSigned });
    if (lifecycle.version !== release.version) throw new Error(`Installed application reports ${lifecycle.version}, expected ${release.version}.`);
    Object.assign(evidence, {
      status: "passed", release: release.version, channel: release.channel,
      origin: receipt.origin, filename: acquired.artifact.filename, size: acquired.artifact.size,
      sha256: acquired.artifact.sha256, signing: acquired.artifact.signing, lifecycle,
    });
    fs.writeFileSync(output, JSON.stringify(evidence, null, 2) + "\n", { flag: "wx" });
    console.log(`PASS: browser-acquired ${acquired.artifact.filename} installed, opened, and uninstalled on ${target}.`);
  } catch (error) {
    evidence.error = { message: error instanceof Error ? error.message : String(error) };
    fs.writeFileSync(output, JSON.stringify(evidence, null, 2) + "\n", { flag: "wx" });
    throw error;
  }
}

main().catch((error) => {
  console.error(`FAIL: public native acquisition: ${error.message}`);
  process.exitCode = 1;
});
