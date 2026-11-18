import assert from "node:assert/strict";
import { createHash, createPublicKey, verify } from "node:crypto";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { message } from "../scripts/sign-desktop-release.mjs";

const publicKeyBase64 = "rpO/4qFr05C2WiIrf0uznnhW2jDxe2r2rEqXHGzrZVo=";

test("the desktop update manifest is signed by the product-pinned Ed25519 key", async () => {
  const raw = await readFile(new URL("../downloads/release.json", import.meta.url));
  const proof = JSON.parse(await readFile(new URL("../downloads/release.json.sig", import.meta.url), "utf8"));
  const publicBytes = Buffer.from(publicKeyBase64, "base64");
  const digest = createHash("sha256").update(raw).digest("hex");
  const keyId = `sha256:${createHash("sha256").update(publicBytes).digest("hex")}`;
  assert.deepEqual({ schema: proof.schema, algorithm: proof.algorithm, key_id: proof.key_id,
    manifest_sha256: proof.manifest_sha256 }, {
    schema: "contextoctopus.desktop-release-signature/1", algorithm: "ed25519",
    key_id: keyId, manifest_sha256: digest,
  });
  const key = createPublicKey({
    key: Buffer.concat([Buffer.from("302a300506032b6570032100", "hex"), publicBytes]),
    format: "der", type: "spki",
  });
  assert.equal(verify(null, message(digest), key, Buffer.from(proof.signature, "base64")), true);
});

test("a Windows checkout preserves the exact signed desktop metadata bytes", async () => {
  const attributes = await readFile(new URL("../../../.gitattributes", import.meta.url), "utf8");
  const lines = new Set(attributes.split(/\r?\n/));
  for (const path of ["release.json", "release.json.sig"]) {
    assert(lines.has(`official/site/downloads/${path} text eol=lf`));
  }
});
