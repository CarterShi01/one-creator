import { createHash } from "node:crypto";
import { deflateRawSync } from "node:zlib";

const digest = (bytes) => createHash("sha256").update(bytes).digest("hex");

function crc32(bytes) {
  let crc = -1;
  for (const byte of bytes) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = crc >>> 1 ^ -(crc & 1) & 0xedb88320;
  }
  return (crc ^ -1) >>> 0;
}

export function zip(entries) {
  const locals = [], directory = [];
  let offset = 0;
  for (const [path, content, mode = 0o100600] of entries) {
    const name = Buffer.isBuffer(path) ? path : Buffer.from(path);
    const bytes = Buffer.from(content), compressed = deflateRawSync(bytes);
    const local = Buffer.alloc(30), central = Buffer.alloc(46);
    local.writeUInt32LE(0x04034b50);
    local.writeUInt16LE(20, 4); local.writeUInt16LE(0x800, 6); local.writeUInt16LE(8, 8);
    local.writeUInt32LE(crc32(bytes), 14);
    local.writeUInt32LE(compressed.length, 18); local.writeUInt32LE(bytes.length, 22);
    local.writeUInt16LE(name.length, 26);
    central.writeUInt32LE(0x02014b50);
    central.writeUInt16LE(0x314, 4); central.writeUInt16LE(20, 6);
    central.writeUInt16LE(0x800, 8); central.writeUInt16LE(8, 10);
    central.writeUInt32LE(crc32(bytes), 16);
    central.writeUInt32LE(compressed.length, 20); central.writeUInt32LE(bytes.length, 24);
    central.writeUInt16LE(name.length, 28);
    central.writeUInt32LE((mode << 16) >>> 0, 38); central.writeUInt32LE(offset, 42);
    locals.push(local, name, compressed); directory.push(central, name);
    offset += local.length + name.length + compressed.length;
  }
  const central = Buffer.concat(directory), end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50); end.writeUInt16LE(entries.length, 8); end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(central.length, 12); end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, central, end]);
}

export function resourcePackage(files = [["notes/readme.md", "# Shared project\nA fixed snapshot."]], patch = {}) {
  const entries = files.map(([path, value]) => [path, Buffer.from(value)]);
  const manifest = {
    schema: "oc.resource-package/1", kind: "project",
    source: { ref: "project://shared-example", title: "Shared example", revision: "7" },
    metadata: {}, created_at: "2026-11-27T07:00:00Z",
    files: entries.map(([path, bytes]) => ({
      path, size: bytes.length, sha256: digest(bytes), media_type: "text/plain",
    })),
    dependencies: [], excluded: [], ...patch,
  };
  const bytes = zip([[".oc/resource-package.json", JSON.stringify(manifest)], ...entries]);
  return { bytes, manifest, entries, digest: digest(bytes) };
}

export function resourcePayload(context, resource, overrides = {}) {
  return {
    intent_id: "intent-resource-preview", draft_id: "draft-resource-preview", draft_revision: 1,
    recipients: [context.recipient.account.id], subject: "Shared example", body: "A private snapshot.",
    package_base64: resource.bytes.toString("base64"), package_digest: resource.digest,
    human_confirmation: {
      draft_revision: 1, package_digest: resource.digest,
      confirmed_at: new Date(context.clock()).toISOString(),
    }, ...overrides,
  };
}
