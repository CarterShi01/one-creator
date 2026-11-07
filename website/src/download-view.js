import { signingPresentation } from "./release-contract.js";

export function platformLabel(artifact) {
  if (artifact.platform === "windows") return "Windows x64";
  return artifact.arch === "arm64" ? "Mac Apple Silicon" : "Mac Intel";
}

export function platformHint(platform = "", userAgent = "") {
  const value = `${platform} ${userAgent}`;
  if (/iPhone|iPad|Android/i.test(value)) return "On mobile? Download on your Windows PC or Mac.";
  if (/Mac/i.test(value)) return "On a Mac? Choose Apple Silicon or Intel. Check Apple menu → About This Mac.";
  if (/Win/i.test(value)) return "On Windows? Choose the x64 installer below.";
  return "Choose your computer below. macOS users: check About This Mac for your chip.";
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

export function renderDownloads(catalog) {
  return catalog.artifacts.map((artifact) => {
    const label = platformLabel(artifact);
    const signature = signingPresentation(artifact);
    const available = artifact.available === true && artifact.url ===
      `/downloads/oc/${catalog.version}/${artifact.filename}`;
    return `<article class="download-card" data-download-platform="${escapeHtml(artifact.platform)}">
      <div class="download-platform"><span aria-hidden="true">${artifact.platform === "windows" ? "⊞" : "⌘"}</span><h3>${label}</h3></div>
      <p class="download-meta">v${escapeHtml(catalog.version)} · ${(artifact.size / 1e6).toFixed(1)} MB · ${escapeHtml(artifact.filename.split(".").pop().toUpperCase())}</p>
      ${available
        ? `<a class="button button-download" href="${escapeHtml(artifact.url)}" download="${escapeHtml(artifact.filename)}" data-native-download>Download for ${label}<span aria-hidden="true">↓</span></a>`
        : `<span class="download-unavailable" role="status">Download unavailable</span><p class="unavailable-detail">No verified installer is published for this platform.</p>`}
      <p class="signing-status">${escapeHtml(signature.compact)} · ${escapeHtml(catalog.label)}</p>
      ${artifact.platform === "macos" && artifact.filename.endsWith(".zip") ? '<p class="signing-status">Unzip, then move OC.app to Applications.</p>' : ""}
      <details class="download-integrity"><summary>File details &amp; SHA-256</summary>
        <dl><div><dt>File</dt><dd>${escapeHtml(artifact.filename)}</dd></div><div><dt>Size</dt><dd>${artifact.size.toLocaleString("en-US")} bytes</dd></div><div><dt>SHA-256${available ? "" : " (expected)"}</dt><dd><code>${escapeHtml(artifact.sha256)}</code></dd></div><div><dt>Signature</dt><dd>${escapeHtml(signature.detail)}</dd></div></dl>
      </details>
    </article>`;
  }).join("\n");
}
