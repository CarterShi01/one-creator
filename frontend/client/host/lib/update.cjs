"use strict";

const { createHash, createPublicKey, verify } = require("node:crypto");
const fs = require("node:fs");
const { mkdir, open, rename, rm, stat } = require("node:fs/promises");
const path = require("node:path");

const OFFICIAL_ORIGIN = "https://oc.enjoyapier.cloud";
const RELEASE_PATH = "/downloads/release.json";
const SIGNATURE_PATH = "/downloads/release.json.sig";
const RELEASE_SCHEMA = 2;
const SIGNATURE_SCHEMA = "contextoctopus.desktop-release-signature/1";
const PUBLIC_KEY_B64 = "rpO/4qFr05C2WiIrf0uznnhW2jDxe2r2rEqXHGzrZVo=";
const VERSION = /^\d+\.\d+\.\d+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?$/;
const SHA256 = /^[a-f0-9]{64}$/;
const MAX_INSTALLER_BYTES = 512 * 1024 * 1024;
const METADATA_TIMEOUT_MS = 15_000;
const DOWNLOAD_TIMEOUT_MS = 30 * 60_000;

class UpdateError extends Error {
  constructor(code, message) {
    super(message);
    this.name = "UpdateError";
    this.code = code;
  }
}

function signatureMessage(digest) {
  return Buffer.from(`ContextOctopus desktop release signature v1\n${digest}\n`, "ascii");
}

function publicKey(raw = PUBLIC_KEY_B64) {
  const bytes = Buffer.from(raw, "base64");
  if (bytes.length !== 32) throw new UpdateError("invalid_release_key", "OC 更新公钥无效。");
  // RFC 8410 Ed25519 SubjectPublicKeyInfo prefix followed by the 32-byte key.
  return createPublicKey({ key: Buffer.concat([Buffer.from("302a300506032b6570032100", "hex"), bytes]),
    format: "der", type: "spki" });
}

function verifyReleaseSignature(raw, signature, key = PUBLIC_KEY_B64) {
  let document;
  try { document = JSON.parse(Buffer.from(signature).toString("utf8")); }
  catch { throw new UpdateError("invalid_release_signature", "官网更新签名格式无效。"); }
  const digest = createHash("sha256").update(raw).digest("hex");
  const expectedKeyId = `sha256:${createHash("sha256").update(Buffer.from(key, "base64")).digest("hex")}`;
  if (!document || document.schema !== SIGNATURE_SCHEMA || document.algorithm !== "ed25519"
      || document.key_id !== expectedKeyId || document.manifest_sha256 !== digest
      || typeof document.signature !== "string") {
    throw new UpdateError("invalid_release_signature", "官网更新签名与版本清单不一致。");
  }
  let bytes;
  try { bytes = Buffer.from(document.signature, "base64"); }
  catch { throw new UpdateError("invalid_release_signature", "官网更新签名编码无效。"); }
  if (bytes.length !== 64 || !verify(null, signatureMessage(digest), publicKey(key), bytes)) {
    throw new UpdateError("invalid_release_signature", "官网更新没有通过 OC 发布公钥验证。");
  }
  return digest;
}

function parts(version) {
  if (typeof version !== "string" || !VERSION.test(version)) {
    throw new UpdateError("invalid_version", "更新版本号无效。");
  }
  const [core, suffix = ""] = version.split(/-(.*)/s);
  return { core: core.split(".").map(Number), suffix };
}

function compareVersions(left, right) {
  const a = parts(left);
  const b = parts(right);
  for (let index = 0; index < 3; index += 1) {
    if (a.core[index] !== b.core[index]) return a.core[index] > b.core[index] ? 1 : -1;
  }
  if (a.suffix === b.suffix) return 0;
  if (!a.suffix) return 1;
  if (!b.suffix) return -1;
  const order = a.suffix.localeCompare(b.suffix, "en", { numeric: true });
  return order === 0 ? 0 : order > 0 ? 1 : -1;
}

function exactKeys(value, expected, label) {
  if (!value || typeof value !== "object" || Array.isArray(value)
      || JSON.stringify(Object.keys(value).sort()) !== JSON.stringify([...expected].sort())) {
    throw new UpdateError("invalid_release", `${label}字段不符合更新合同。`);
  }
}

// Which installers a release of each scope carries, in the order the website
// publishes them (official/site/src/release-contract.js).
const SCOPES = Object.freeze({
  "windows-first": [["windows", "x64"]],
  "all-desktop": [["windows", "x64"], ["macos", "arm64"], ["macos", "x64"]],
});

function nativeTarget(platform, arch) {
  if (platform === "win32" && arch === "x64") return "windows:x64";
  if (platform === "darwin" && ["x64", "arm64"].includes(arch)) return `macos:${arch}`;
  return null;
}

function windowsArtifact(release, artifact) {
  exactKeys(artifact, ["platform", "arch", "filename", "size", "sha256", "contentType", "signing", "available"], "安装包");
  const filename = `OC-${release.version}-win-x64.exe`;
  if (artifact.platform !== "windows" || artifact.arch !== "x64" || artifact.filename !== filename
      || !Number.isSafeInteger(artifact.size) || artifact.size <= 0 || artifact.size > MAX_INSTALLER_BYTES
      || !SHA256.test(artifact.sha256) || artifact.contentType !== "application/vnd.microsoft.portable-executable"
      || !["unsigned", "authenticode"].includes(artifact.signing) || typeof artifact.available !== "boolean"
      || (release.channel === "dev-preview" ? artifact.signing !== "unsigned" : artifact.signing !== "authenticode")) {
    throw new UpdateError("invalid_release", "官网 Windows 安装包元数据无效。");
  }
}

const MAC_CONTENT_TYPES = Object.freeze({ zip: "application/zip", dmg: "application/x-apple-diskimage" });

function macArtifact(release, artifact, arch) {
  exactKeys(artifact, ["platform", "arch", "filename", "size", "sha256", "contentType", "signing", "available"], "安装包");
  const extension = typeof artifact.filename === "string" ? artifact.filename.split(".").pop() : "";
  if (artifact.platform !== "macos" || artifact.arch !== arch || !Object.hasOwn(MAC_CONTENT_TYPES, extension)
      || artifact.filename !== `OC-${release.version}-mac-${arch}.${extension}`
      || !Number.isSafeInteger(artifact.size) || artifact.size <= 0 || artifact.size > MAX_INSTALLER_BYTES
      || !SHA256.test(artifact.sha256) || artifact.contentType !== MAC_CONTENT_TYPES[extension]
      || !["unsigned", "developer-id-notarized"].includes(artifact.signing) || typeof artifact.available !== "boolean"
      || (release.channel === "dev-preview" ? artifact.signing !== "unsigned" : artifact.signing !== "developer-id-notarized")) {
    throw new UpdateError("invalid_release", "官网 Mac 安装包元数据无效。");
  }
}

function parseRelease(raw, { currentVersion, platform = process.platform, arch = process.arch } = {}) {
  let release;
  try { release = JSON.parse(Buffer.from(raw).toString("utf8")); }
  catch { throw new UpdateError("invalid_release", "官网更新清单不是有效 JSON。"); }
  exactKeys(release, ["schemaVersion", "product", "scope", "version", "channel", "label", "releaseNotes", "artifacts"], "版本清单");
  const targets = typeof release.scope === "string" && Object.hasOwn(SCOPES, release.scope) ? SCOPES[release.scope] : null;
  if (release.schemaVersion !== RELEASE_SCHEMA || release.product !== "OC" || !targets
      || !["dev-preview", "release-candidate", "stable"].includes(release.channel)
      || !VERSION.test(release.version) || !Array.isArray(release.releaseNotes)
      || !release.releaseNotes.length || release.releaseNotes.some((note) => typeof note !== "string" || !note.trim())) {
    throw new UpdateError("invalid_release", "官网更新清单身份无效。");
  }
  const own = nativeTarget(platform, arch);
  if (!own) throw new UpdateError("unsupported_platform", "当前更新仅支持 Windows x64 和 Mac。");
  if (!Array.isArray(release.artifacts) || release.artifacts.length !== targets.length) {
    throw new UpdateError("invalid_release", release.scope === "windows-first"
      ? "官网更新清单没有唯一的 Windows 安装包。" : "官网更新清单的安装包与发布范围不一致。");
  }
  // Every installer the release lists is checked, not only this computer's: a
  // manifest that is wrong anywhere is not a manifest to act on.
  targets.forEach(([targetPlatform, targetArch], index) => {
    if (targetPlatform === "windows") windowsArtifact(release, release.artifacts[index]);
    else macArtifact(release, release.artifacts[index], targetArch);
  });
  const artifact = release.artifacts[targets.findIndex(([targetPlatform, targetArch]) => `${targetPlatform}:${targetArch}` === own)];
  if (!artifact) throw new UpdateError("platform_not_released", "这个版本暂未提供 Mac 安装包。");
  if (artifact.available !== true) {
    // A release may list an installer that is not uploaded yet. Windows has always
    // treated that as a manifest it cannot act on; a Mac is simply told there is
    // nothing for it yet.
    if (platform === "win32") throw new UpdateError("invalid_release", "官网 Windows 安装包元数据无效。");
    throw new UpdateError("platform_not_released", "这个版本暂未提供 Mac 安装包。");
  }
  return {
    release,
    artifact: { ...artifact, url: `${OFFICIAL_ORIGIN}/downloads/oc/${release.version}/${artifact.filename}` },
    updateAvailable: compareVersions(release.version, currentVersion) > 0,
  };
}

async function responseBytes(response, label, maxBytes = 1024 * 1024) {
  if (!response.ok || response.redirected) throw new UpdateError("release_unavailable", `${label}暂不可用。`);
  const bytes = Buffer.from(await response.arrayBuffer());
  if (!bytes.length || bytes.length > maxBytes) throw new UpdateError("invalid_release", `${label}大小无效。`);
  return bytes;
}

async function fetchRelease(fetcher, { currentVersion, platform, arch } = {}) {
  const request = { headers: { accept: "application/json" }, credentials: "omit", redirect: "error", cache: "no-store",
    signal: AbortSignal.timeout(METADATA_TIMEOUT_MS) };
  const [manifestResponse, signatureResponse] = await Promise.all([
    fetcher(`${OFFICIAL_ORIGIN}${RELEASE_PATH}`, request),
    fetcher(`${OFFICIAL_ORIGIN}${SIGNATURE_PATH}`, request),
  ]);
  const manifestType = manifestResponse.headers.get("content-type") || "";
  const signatureType = signatureResponse.headers.get("content-type") || "";
  if (!manifestType.includes("application/json") || !signatureType.includes("application/json")) {
    throw new UpdateError("invalid_release", "官网更新源返回了无效内容。");
  }
  const raw = await responseBytes(manifestResponse, "官网更新清单");
  const signature = await responseBytes(signatureResponse, "官网更新签名", 64 * 1024);
  const manifestSha256 = verifyReleaseSignature(raw, signature);
  return { ...parseRelease(raw, { currentVersion, platform, arch }), manifestSha256 };
}

async function downloadArtifact(fetcher, artifact, directory, onProgress = () => {}) {
  await mkdir(directory, { recursive: true, mode: 0o700 });
  const destination = path.join(directory, artifact.filename);
  const partial = `${destination}.partial`;
  await rm(partial, { force: true });
  const response = await fetcher(artifact.url, { credentials: "omit", redirect: "error", cache: "no-store",
    signal: AbortSignal.timeout(DOWNLOAD_TIMEOUT_MS) });
  // Electron's main-process net.fetch currently leaves Response.url empty even
  // for a successful direct request.  `redirect: "error"` still fails every
  // redirect before a response is returned, and a non-empty final URL must
  // continue to match the signed artifact URL exactly.
  if (!response.ok || response.redirected || (response.url && response.url !== artifact.url) || !response.body) {
    throw new UpdateError("download_failed", "安装包下载失败或被重定向。");
  }
  if (response.headers.get("content-type") !== artifact.contentType
      || Number(response.headers.get("content-length")) !== artifact.size) {
    throw new UpdateError("download_failed", "安装包响应与发布清单不一致。");
  }
  const handle = await open(partial, "wx", 0o600);
  const hash = createHash("sha256");
  let received = 0;
  try {
    const reader = response.body.getReader();
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const chunk = Buffer.from(value);
      received += chunk.length;
      if (received > artifact.size) throw new UpdateError("download_failed", "安装包超过发布清单大小。");
      hash.update(chunk);
      let offset = 0;
      while (offset < chunk.length) {
        const { bytesWritten } = await handle.write(chunk, offset, chunk.length - offset, null);
        if (!Number.isSafeInteger(bytesWritten) || bytesWritten <= 0) {
          throw new UpdateError("download_failed", "安装包没有完整写入磁盘。");
        }
        offset += bytesWritten;
      }
      onProgress(Math.min(1, received / artifact.size));
    }
    await handle.sync();
  } catch (error) {
    await handle.close().catch(() => {});
    await rm(partial, { force: true });
    throw error;
  }
  await handle.close();
  if (received !== artifact.size || hash.digest("hex") !== artifact.sha256) {
    await rm(partial, { force: true });
    throw new UpdateError("download_failed", "安装包 SHA-256 校验失败。");
  }
  await rm(destination, { force: true });
  await rename(partial, destination);
  const details = await stat(destination);
  if (!details.isFile() || details.size !== artifact.size) throw new UpdateError("download_failed", "下载文件状态无效。");
  return destination;
}

function fileSha256(filename) {
  const hash = createHash("sha256");
  const descriptor = fs.openSync(filename, "r");
  const buffer = Buffer.allocUnsafe(1024 * 1024);
  try {
    let count;
    do {
      count = fs.readSync(descriptor, buffer, 0, buffer.length, null);
      if (count) hash.update(buffer.subarray(0, count));
    } while (count);
  } finally { fs.closeSync(descriptor); }
  return hash.digest("hex");
}

module.exports = {
  DOWNLOAD_TIMEOUT_MS, MAX_INSTALLER_BYTES, METADATA_TIMEOUT_MS, OFFICIAL_ORIGIN, PUBLIC_KEY_B64, RELEASE_PATH, SIGNATURE_PATH,
  SIGNATURE_SCHEMA, UpdateError, compareVersions, downloadArtifact,
  fetchRelease, fileSha256, parseRelease, signatureMessage, verifyReleaseSignature,
};
