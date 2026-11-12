import { createHash, createPrivateKey, sign } from "node:crypto";
import { chmod, lstat, readFile, writeFile } from "node:fs/promises";
import { isAbsolute, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const descriptor = new URL("../downloads/release.json", import.meta.url);
const output = new URL("../downloads/release.json.sig", import.meta.url);
const publicKeyBase64 = "rpO/4qFr05C2WiIrf0uznnhW2jDxe2r2rEqXHGzrZVo=";
const schema = "contextoctopus.desktop-release-signature/1";

function fail(message) { throw new Error(message); }

export function message(digest) {
  return Buffer.from(`ContextOctopus desktop release signature v1\n${digest}\n`, "ascii");
}

export async function signDesktopRelease({ keyPath = process.env.OC_DESKTOP_RELEASE_SIGNING_KEY } = {}) {
  if (!keyPath || !isAbsolute(keyPath)) fail("OC_DESKTOP_RELEASE_SIGNING_KEY must be an absolute owner-only key path");
  const keyFile = resolve(keyPath);
  const info = await lstat(keyFile);
  if (!info.isFile() || info.isSymbolicLink() || (info.mode & 0o077) !== 0 || info.uid !== process.geteuid()) {
    fail("desktop release signing key must be one owner-only regular file");
  }
  const key = createPrivateKey(await readFile(keyFile));
  if (key.asymmetricKeyType !== "ed25519") fail("desktop release signing key must be Ed25519");
  const jwk = key.export({ format: "jwk" });
  const publicBytes = Buffer.from(jwk.x, "base64url");
  if (publicBytes.toString("base64") !== publicKeyBase64) fail("desktop release key differs from the product-pinned key");
  const raw = await readFile(descriptor);
  const digest = createHash("sha256").update(raw).digest("hex");
  const document = {
    schema, algorithm: "ed25519",
    key_id: `sha256:${createHash("sha256").update(publicBytes).digest("hex")}`,
    manifest_sha256: digest,
    signature: sign(null, message(digest), key).toString("base64"),
  };
  await writeFile(output, `${JSON.stringify(document, null, 2)}\n`, { mode: 0o644 });
  await chmod(output, 0o644);
  return { descriptor: fileURLToPath(descriptor), signature: fileURLToPath(output), digest };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  signDesktopRelease().then((receipt) => console.log(`Signed desktop release ${receipt.digest}.`))
    .catch((error) => { console.error(error.message); process.exitCode = 1; });
}
