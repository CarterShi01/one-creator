import assert from "node:assert/strict";
import test from "node:test";

import { homeInstallOptions } from "../dist/panel/src/home/install-options.js";

const publication = {
  officialHome: "https://contextoctopus.example",
  installerUrl: "https://releases.contextoctopus.example/installer/v1.2.3/contextoctopus-installer",
  installerSha256: "a".repeat(64),
  releaseUrl: "https://oc.enjoyapier.cloud/releases/personal/v1.2.3/release.tar.gz",
  releaseVersion: "1.2.3",
  marketplaceUrl: "https://marketplace.digitalocean.com/apps/contextoctopus",
};

test("unpublished installation never emits a command or outbound URL", () => {
  const result = homeInstallOptions(null);
  assert.equal(result.schema, "contextoctopus.install-options/1");
  assert.deepEqual(result.options.map((option) => option.status), [
    "unavailable", "unavailable", "unavailable",
  ]);
  assert.ok(result.options.every((option) => option.command === null && option.action_url === null));
  assert.ok(result.options.every((option) => option.reason === result.options[0].reason));
  assert.match(result.options[0].reason, /public availability checks/);
  assert.doesNotMatch(result.options[0].reason, /backup|restore|rollback/i);
});

test("published installation binds every placement to one immutable release", () => {
  const result = homeInstallOptions(publication);
  const [local, cloud, existing] = result.options;
  assert.equal(local.status, "available");
  assert.match(local.command, /sha256sum --check/);
  assert.match(local.command, /--target local/);
  assert.match(local.command, /--official-home https:\/\/contextoctopus\.example/);
  assert.match(local.command, /--official-home https:\/\/contextoctopus\.example --apply$/);
  assert.equal(cloud.action_url, publication.marketplaceUrl);
  assert.equal(cloud.command, null);
  assert.match(existing.command, /--target existing-server/);
  assert.match(existing.command, /--apply$/);
  assert.ok(result.options.every((option) => option.release_version === "1.2.3"));
});

test("verified local and existing-server installation do not wait for Marketplace review", () => {
  const result = homeInstallOptions({ ...publication, marketplaceUrl: null });
  const [local, cloud, existing] = result.options;
  assert.equal(local.status, "available");
  assert.equal(existing.status, "available");
  assert.equal(cloud.status, "unavailable");
  assert.equal(cloud.action_url, null);
  assert.equal(cloud.command, null);
  assert.equal(cloud.release_version, null);
  assert.match(cloud.reason, /provider review/);
  assert.match(local.command, /--target local/);
  assert.match(existing.command, /--target existing-server/);
});

test("installation publication rejects unsafe and partial trust material", () => {
  assert.throws(() => homeInstallOptions({ ...publication, installerUrl: "http://releases.example/installer" }), /public HTTPS/);
  assert.throws(() => homeInstallOptions({ ...publication, releaseUrl: "https://mirror.example/release.tar.gz" }), /dedicated host/);
  assert.throws(() => homeInstallOptions({ ...publication, releaseUrl: "https://oc.enjoyapier.cloud/personal/release.tar.gz" }), /reviewed fallback/);
  assert.throws(() => homeInstallOptions({ ...publication, installerSha256: "ABC" }), /SHA-256/);
  assert.throws(() => homeInstallOptions({ ...publication, marketplaceUrl: "https://user:secret@example.com/app" }), /credential-free/);
});
