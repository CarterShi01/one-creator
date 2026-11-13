export function updateMetadataPath(artifact) {
  const platform = artifact.platform === "windows" ? "win32" : artifact.platform === "macos" ? "darwin" : null;
  if (!platform || !["x64", "arm64"].includes(artifact.arch)) throw new TypeError("Unsupported updater target");
  return `/downloads/updates/${platform}-${artifact.arch}/${platform === "win32" ? "latest.yml" : "latest-mac.yml"}`;
}

export function buildUpdateMetadata(catalog, verifiedFiles) {
  const updates = new Map();
  if (catalog.channel !== "stable") return updates;
  for (const artifact of catalog.artifacts) {
    if (!artifact.available || artifact.signing === "unsigned" || artifact.platform === "macos" && !artifact.filename.endsWith(".zip")) continue;
    const url = `/downloads/oc/${catalog.version}/${artifact.filename}`;
    const verified = verifiedFiles.get(url);
    if (!verified || !verified.sha512 || verified.artifact.sha256 !== artifact.sha256 || verified.stat.size !== artifact.size) {
      throw new Error("Update metadata requires the exact verified native artifact");
    }
    const file = { url, sha512: verified.sha512, size: artifact.size };
    updates.set(updateMetadataPath(artifact), `${JSON.stringify({
      version: catalog.version, files: [file], path: url, sha512: file.sha512,
    }, null, 2)}\n`);
  }
  return updates;
}
