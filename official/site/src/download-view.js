import { bi, escapeHtml } from "./bilingual.js";
import { desktopScopes, releasePresentation, signingPresentation } from "./release-contract.js";

const names = {
  "windows:x64": { en: "Windows", zh: "Windows", detail: { en: "Windows 10 or 11", zh: "Windows 10 或 11" } },
  "macos:arm64": { en: "Mac with Apple chip", zh: "Mac（Apple 芯片）", detail: { en: "M1 or newer, 2020 and later", zh: "M1 及更新机型，2020 年以后" } },
  "macos:x64": { en: "Mac with Intel chip", zh: "Mac（Intel 芯片）", detail: { en: "Older Macs", zh: "较早的 Mac" } },
};

export function platformName(artifact) {
  return names[`${artifact.platform}:${artifact.arch}`];
}

/**
 * Which installer this visitor most likely needs. A Mac never reveals its chip
 * reliably (Safari reports every Mac as Intel), so `arch` is null unless the
 * browser states it; the page then offers Apple chip first and says so.
 */
export function detectPlatform(platform = "", userAgent = "", architecture = "") {
  const value = `${platform} ${userAgent}`;
  if (/iPhone|iPad|iPod|Android/i.test(value)) return { os: "mobile", arch: null };
  if (/Mac/i.test(value)) {
    return { os: "macos", arch: architecture === "arm" ? "arm64" : architecture === "x86" ? "x64" : null };
  }
  if (/Win/i.test(value)) return { os: "windows", arch: "x64" };
  if (/Linux|X11|CrOS/i.test(value)) return { os: "linux", arch: null };
  return { os: "unknown", arch: null };
}

export function isAvailable(catalog, artifact) {
  return artifact.available === true && artifact.url === `/downloads/oc/${catalog.version}/${artifact.filename}`;
}

/** The installer to put on the main button, or null when the visitor has to choose. */
export function recommendedArtifact(catalog, detected) {
  if (detected.os !== "macos" && detected.os !== "windows") return null;
  const arch = detected.arch ?? (detected.os === "macos" ? "arm64" : "x64");
  const artifact = catalog.artifacts.find((candidate) => candidate.platform === detected.os && candidate.arch === arch);
  return artifact && isAvailable(catalog, artifact) ? artifact : null;
}

function megabytes(size) {
  return `${Math.round(size / 1e6)} MB`;
}

const downloadIcon = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M10 3v10m0 0 4-4m-4 4-4-4M4 16.5h12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';

export function renderDownloads(catalog) {
  const presentation = releasePresentation(catalog);
  const allTargets = desktopScopes["all-desktop"].map(([platform, arch]) => ({ platform, arch }));
  const rows = allTargets.map((target) => {
    const artifact = catalog.artifacts.find((candidate) => candidate.platform === target.platform && candidate.arch === target.arch);
    const name = platformName(target);
    if (!artifact) return `<li class="dl" data-download-platform="${escapeHtml(target.platform)}" data-download-arch="${escapeHtml(target.arch)}">
      <div class="dl-name"><strong>${bi(name.en, name.zh)}</strong><small>${bi(name.detail.en, name.detail.zh)}</small></div>
      <span class="dl-unavailable" role="status">${bi("Frozen while Windows is completed", "Windows 完成前暂缓")}</span>
    </li>`;
    const available = isAvailable(catalog, artifact);
    return `<li class="dl" data-download-platform="${escapeHtml(artifact.platform)}" data-download-arch="${escapeHtml(artifact.arch)}">
      <div class="dl-name"><strong>${bi(name.en, name.zh)}</strong><small>${bi(name.detail.en, name.detail.zh)} · ${megabytes(artifact.size)}</small></div>
      ${available
        ? `<a class="btn btn-ghost" href="${escapeHtml(artifact.url)}" download="${escapeHtml(artifact.filename)}" data-native-download>${downloadIcon}${bi("Download", "下载")}</a>`
        : `<span class="dl-unavailable" role="status">${bi("Not available yet", "暂未提供")}</span>`}
    </li>`;
  }).join("\n");
  const files = catalog.artifacts.map((artifact) => {
    const signature = signingPresentation(artifact);
    return `<div><dt>${escapeHtml(artifact.filename)}</dt><dd>${artifact.size.toLocaleString("en-US")} bytes · ${escapeHtml(signature.detail)}<br><code>SHA-256${isAvailable(catalog, artifact) ? "" : " (expected)"} ${escapeHtml(artifact.sha256)}</code></dd></div>`;
  }).join("");
  const zipped = catalog.artifacts.some((artifact) => artifact.platform === "macos" && artifact.filename.endsWith(".zip"));
  const edgeResume = catalog.artifacts.some((artifact) => artifact.available &&
    artifact.platform === "windows" && artifact.signing === "unsigned")
    ? `<p class="fine download-resume-note" role="note">${bi(
      "Private preview on Edge: after you choose Save in the unsigned-installer warning, open Downloads (Ctrl+J). If the item still says Paused, choose Resume once—do not start a second download.",
      "Edge 内测下载：在未签名安装程序警告中选择“保存”后，请打开“下载”（Ctrl+J）。如果该条目仍显示“已暂停”，请选择一次“恢复”，不要重复开始新的下载。")}</p>`
    : "";
  return `<ul class="dl-list">${rows}</ul>
    <p class="fine">${bi(`Version ${escapeHtml(catalog.version)} · ${presentation.badge.en}. ${presentation.note.en}`,
      `版本 ${escapeHtml(catalog.version)} · ${presentation.badge.zh}。${presentation.note.zh}`)}</p>
    ${edgeResume}
    <details class="download-integrity"><summary>${bi("Using a Mac?", "使用 Mac？")}</summary>
      <p>${bi("To see which Mac you have, open the Apple menu, choose About This Mac, and look for “Chip” or “Processor”.",
        "想知道是哪种 Mac：点左上角的苹果菜单，选「关于本机」，查看「芯片」或「处理器」。")}</p>
      ${zipped ? `<p>${bi("After downloading, open the file, then drag OC into Applications.", "下载后打开文件，再把 OC 拖进「应用程序」。")}</p>` : ""}
    </details>
    <details class="download-integrity"><summary>${bi("File details and checksums", "文件信息与校验值")}</summary><dl>${files}</dl></details>`;
}
