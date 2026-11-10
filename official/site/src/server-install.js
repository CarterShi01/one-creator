import { bi } from "./bilingual.js";

const schema = "oc.server-acquisition/2";
const origins = new Set(["https://oc.enjoyapier.cloud"]);
const digest = /^[a-f0-9]{64}$/;
const platforms = ["linux-x86_64", "linux-arm64"];

// The catalog is produced by deployment/native/release.py from one publicly
// verified, signed runtime release. install.sh downloads the pinned runtime
// archive itself, so the command carries no version or checksum.
export function validateServerCatalog(value) {
  if (!value || value.schema !== schema || !["available", "unavailable"].includes(value.status) ||
      !origins.has(value.official_origin)) {
    throw new Error("Invalid Linux server catalog");
  }
  if (value.status === "unavailable") {
    if (typeof value.reason !== "string" || !value.reason || value.command !== null ||
        value.version !== null || value.release_id !== null || value.manifest !== null ||
        value.signature !== null || value.runtime !== null || value.bootstrap !== null) {
      throw new Error("Unavailable server catalog cannot advertise an installer");
    }
    return value;
  }
  if (!/^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/.test(value.version) || value.reason !== null ||
      typeof value.release_id !== "string" || !value.release_id.startsWith(`${value.version}-`) ||
      !/-[0-9a-f]{12}$/.test(value.release_id) ||
      value.command !== `curl -fsSL ${value.official_origin}/install.sh | sudo bash` ||
      !digest.test(value.manifest?.sha256) || !digest.test(value.bootstrap?.sha256) ||
      !Number.isSafeInteger(value.bootstrap.size) || value.bootstrap.size <= 0 || value.bootstrap.size > 64 * 1024 ||
      !value.runtime || Object.keys(value.runtime).sort().join(",") !== [...platforms].sort().join(",")) {
    throw new Error("Invalid verified Linux installation metadata");
  }
  const base = `${value.official_origin}/releases/native/${value.version}/`;
  const files = [
    [value.manifest.url, "release.json"],
    [value.signature?.url, "release.json.sig"],
    ...platforms.map((platform) => [value.runtime[platform]?.url, `oc-runtime-${value.version}-${platform}.tar.xz`]),
  ];
  for (const [url, filename] of files) {
    if (url !== `${base}${filename}`) throw new Error("Linux files must use the immutable official publication");
  }
  for (const platform of platforms) {
    const artifact = value.runtime[platform];
    if (!digest.test(artifact.sha256) || !Number.isSafeInteger(artifact.size) || artifact.size <= 0) {
      throw new Error("Invalid verified Linux runtime metadata");
    }
  }
  return value;
}

function escapeHtml(value) {
  return value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

const notPublished = bi("The server version is not published yet. Please check back soon.",
  "服务器版本尚未发布，请稍后再来。");

export function renderServerInstall(catalog) {
  validateServerCatalog(catalog);
  if (catalog.status !== "available") {
    return `<div class="server-install" data-server-install data-server-version="" data-server-digest="">
      <p class="server-status" data-server-status role="status">${notPublished}</p>
    </div>`;
  }
  return `<div class="server-install" data-server-install data-server-version="${catalog.version}" data-server-digest="${catalog.bootstrap.sha256}">
    <p class="server-lead">${bi("Run this one line on your server:", "在服务器上运行这一行命令：")}</p>
    <div class="command"><code data-server-command>${escapeHtml(catalog.command)}</code><button class="btn btn-ghost btn-sm" type="button" data-server-copy disabled>${bi("Copy", "复制")}</button></div>
    <p class="fine">${bi("It sets up secure access for you: no Docker, no domain name and no certificates to arrange. When it finishes it shows a link. Open it and sign in to confirm the OC is yours.",
      "它会自动配置好安全访问：不需要 Docker，不需要域名，也不用自己申请证书。安装完成后会显示一个链接，打开并登录，确认这个 OC 属于你。")}</p>
    <p class="server-status fine" data-server-status role="status">${bi(`Version ${escapeHtml(catalog.version)} · signed official files`, `版本 ${escapeHtml(catalog.version)} · 官方签名文件`)}</p>
    <noscript><p class="fine">Select the line above and copy it.</p></noscript>
    <details class="download-integrity" data-server-files><summary>${bi("File details and checksums", "文件信息与校验值")}</summary><dl><div><dt><a href="${escapeHtml(catalog.manifest.url)}">release.json</a></dt><dd>${bi("Signed list of this version's files", "本版本文件的签名清单")}</dd></div>${platforms.map((platform) => `<div><dt><a href="${escapeHtml(catalog.runtime[platform].url)}">${platform}</a></dt><dd><code>SHA-256 ${catalog.runtime[platform].sha256}</code></dd></div>`).join("")}</dl></details>
  </div>`;
}

// The copy button only works after the live catalog confirms the command the
// page was built with. Anything else removes the command instead of guessing.
export function wireServerInstall(document, { fetchCatalog = () => fetch("/server/catalog.json", {
  credentials: "omit", cache: "no-store", headers: { accept: "application/json" },
}), clipboard = navigator.clipboard } = {}) {
  const root = document.querySelector("[data-server-install]");
  const button = root?.querySelector("[data-server-copy]");
  if (!root || !button) return Promise.resolve();
  const command = root.querySelector("[data-server-command]");
  const status = root.querySelector("[data-server-status]");
  button.disabled = true;
  let verifiedCommand = null;
  button.addEventListener("click", async () => {
    if (!verifiedCommand) return;
    try {
      await clipboard.writeText(verifiedCommand);
      status.innerHTML = bi("Copied. Paste it into a terminal on your server.", "已复制。粘贴到服务器的终端里运行。");
    } catch {
      status.innerHTML = bi("Could not copy automatically. Select the line above and copy it.", "无法自动复制，请选中上面这一行手动复制。");
    }
  });
  return (async () => {
    try {
      const response = await fetchCatalog();
      if (!response.ok || !response.headers.get("content-type")?.startsWith("application/json")) {
        throw new Error("Linux installation catalog is unavailable");
      }
      const catalog = validateServerCatalog(await response.json());
      if (catalog.status !== "available" || catalog.version !== root.dataset.serverVersion ||
          catalog.bootstrap.sha256 !== root.dataset.serverDigest || catalog.command !== command.textContent) {
        throw new Error("The published Linux installer differs from this page");
      }
      verifiedCommand = catalog.command;
      button.disabled = false;
    } catch {
      verifiedCommand = null;
      root.querySelector(".command")?.remove();
      root.querySelector(".server-lead")?.remove();
      root.querySelector("[data-server-files]")?.remove();
      status.innerHTML = bi("The server version cannot be confirmed right now. Reload this page, or try again later.",
        "暂时无法确认服务器版本。请刷新页面，或稍后再试。");
    }
  })();
}
