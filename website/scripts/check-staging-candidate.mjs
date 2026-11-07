import assert from "node:assert/strict";
import { realpath } from "node:fs/promises";
import { isAbsolute, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { canonicalCandidateOrigin, verifyPublicationCandidate } from "./release-candidate-publication.mjs";

const productionOrigins = new Set([
  "https://oc.enjoyapier.cloud/",
  "https://contextoctopus.com/",
  "https://www.contextoctopus.com/",
]);
const productionDeployHosts = new Set(["beijing-idea-factory", "211.159.154.240"]);

export function stagingOrigin(value) {
  const origin = canonicalCandidateOrigin(value);
  assert(!productionOrigins.has(origin), "Staging publication refuses every production public origin.");
  return origin;
}

export function stagingDeployHost(value) {
  assert(typeof value === "string" && /^[A-Za-z0-9._-]+(?:@[A-Za-z0-9.-]+)?$/.test(value),
    "Staging deploy host must be one explicit hostname or user@hostname without options.");
  const hostname = value.includes("@") ? value.slice(value.indexOf("@") + 1) : value;
  assert(!productionDeployHosts.has(hostname), "Staging publication refuses the production deployment host.");
  return value;
}

export function stagingAllowedHosts(value, origin) {
  assert(typeof value === "string" && value.length <= 1024, "Staging acquisition host allowlist is required and bounded.");
  const hosts = value.split(",").map((item) => item.trim()).filter(Boolean);
  assert(hosts.length > 0 && hosts.length <= 10 && new Set(hosts).size === hosts.length,
    "Staging acquisition host allowlist must contain one to ten unique hostnames.");
  assert(hosts.every((host) => host === host.toLowerCase() && /^[a-z0-9.-]+$/.test(host) && !host.startsWith(".")
    && !host.endsWith(".") && !host.includes("..")), "Staging acquisition allowlist contains an invalid hostname.");
  const hostname = new URL(origin).hostname;
  assert(hosts.includes(hostname), "Staging acquisition allowlist does not include the staging origin hostname.");
  return hosts;
}

export async function checkStagingCandidate({ candidateRoot, sourceSha, runId, version,
  candidatePublicOrigin, stagingPublicOrigin, deployHost, allowedHosts }) {
  assert(isAbsolute(candidateRoot), "Staging candidate root must be absolute.");
  const canonicalRoot = await realpath(candidateRoot);
  assert.equal(canonicalRoot, resolve(candidateRoot), "Staging candidate root cannot traverse a linked directory.");
  const manifest = await verifyPublicationCandidate({
    candidateRoot,
    expectedSourceSha: sourceSha,
    expectedRunId: runId,
    expectedVersion: version,
    expectedPublicOrigin: candidatePublicOrigin,
  });
  const origin = stagingOrigin(stagingPublicOrigin);
  const host = stagingDeployHost(deployHost);
  const acquisitionHosts = stagingAllowedHosts(allowedHosts, origin);
  return {
    schema: "oc.desktop-staging-publication-plan/1",
    candidate_id: manifest.candidate_id,
    candidate_root: canonicalRoot,
    source_sha: manifest.source_sha,
    workflow_run_id: manifest.workflow_run_id,
    version: manifest.release.version,
    candidate_public_origin: manifest.public_origin,
    staging_public_origin: origin,
    acquisition_allowed_hosts: acquisitionHosts,
    deploy_host: host,
    remote_root: "/var/www/contextoctopus-staging",
    rebuild_source: false,
    production_targets_forbidden: true,
  };
}

async function run() {
  assert.equal(process.argv.length, 2, "Staging candidate check accepts environment inputs only.");
  const plan = await checkStagingCandidate({
    candidateRoot: process.env.OC_STAGING_CANDIDATE_ROOT,
    sourceSha: process.env.OC_STAGING_SOURCE_SHA,
    runId: process.env.OC_STAGING_RUN_ID,
    version: process.env.OC_STAGING_VERSION,
    candidatePublicOrigin: process.env.OC_CANDIDATE_PUBLIC_ORIGIN,
    stagingPublicOrigin: process.env.OC_STAGING_PUBLIC_ORIGIN,
    deployHost: process.env.OC_STAGING_DEPLOY_HOST,
    allowedHosts: process.env.OC_STAGING_ALLOWED_HOSTS,
  });
  process.stdout.write(`${JSON.stringify(plan)}\n`);
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  run().catch((error) => {
    console.error(`FAIL: staging candidate: ${error.message}`);
    process.exitCode = 1;
  });
}
