const schema = "oc.server-acquisition/2";
const origins = new Set(["https://oc.enjoyapier.cloud"]);
const digest = /^[a-f0-9]{64}$/;
const platforms = ["linux-x86_64", "linux-arm64"];

// The catalog is produced by deployment/native/release.py from one publicly
// verified, signed runtime release. There is no container image or separate
// installer any more: install.sh downloads the pinned runtime archive itself.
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
    ...platforms.map((platform) => [value.runtime[platform]?.url, `oc-runtime-${value.version}-${platform}.tar.gz`]),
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

export function renderServerInstall(catalog) {
  validateServerCatalog(catalog);
  const available = catalog.status === "available";
  return `<div class="server-install" data-server-install data-server-version="${catalog.version || ""}" data-server-digest="${catalog.bootstrap?.sha256 || ""}">
    <div class="server-terminal"><div class="server-terminal-bar"><span aria-hidden="true">● ● ●</span><span>YOUR LINUX SERVER</span></div>
      <pre><code data-server-command>${available ? escapeHtml(catalog.command) : "Installation is not published yet."}</code></pre>
      <button class="button button-primary" type="button" data-server-copy disabled>Copy install command <span aria-hidden="true">↗</span></button>
    </div>
    <p class="server-status" data-server-status role="status">${available ? `OC ${escapeHtml(catalog.version)} · signed official files · no Docker, domain or certificate setup.` : escapeHtml(catalog.reason)}</p>
    ${available ? `<noscript><p>Select and copy the command above.</p></noscript><details class="download-integrity" data-server-files><summary>Fixed-version files &amp; verification</summary><p><a href="${escapeHtml(catalog.manifest.url)}">Signed release manifest</a></p>${platforms.map((platform) => `<p><a href="${escapeHtml(catalog.runtime[platform].url)}">${platform}</a><br><code>SHA-256 ${catalog.runtime[platform].sha256}</code></p>`).join("")}</details>` : ""}
  </div>`;
}

export function wireServerInstall(document, { fetchCatalog = () => fetch("/server/catalog.json", {
  credentials: "omit", cache: "no-store", headers: { accept: "application/json" },
}), clipboard = navigator.clipboard } = {}) {
  const root = document.querySelector("[data-server-install]");
  if (!root) return Promise.resolve();
  const button = root.querySelector("[data-server-copy]");
  const command = root.querySelector("[data-server-command]");
  const status = root.querySelector("[data-server-status]");
  button.disabled = true;
  let verifiedCommand = null;
  button.addEventListener("click", async () => {
    if (!verifiedCommand) return;
    try {
      await clipboard.writeText(verifiedCommand);
      status.textContent = "Copied. Run it in an SSH terminal on your Linux server.";
    } catch {
      status.textContent = "Clipboard access was blocked. Select and copy the verified command above.";
    }
  });
  return (async () => {
    try {
      const response = await fetchCatalog();
      if (!response.ok || !response.headers.get("content-type")?.startsWith("application/json")) {
        throw new Error("Linux installation catalog is unavailable");
      }
      const catalog = validateServerCatalog(await response.json());
      if (catalog.status !== "available") throw new Error(catalog.reason);
      if (catalog.version !== root.dataset.serverVersion || catalog.bootstrap.sha256 !== root.dataset.serverDigest ||
          catalog.command !== command.textContent) {
        throw new Error("The published Linux installer changed. Reload before copying.");
      }
      verifiedCommand = catalog.command;
      button.disabled = false;
    } catch (error) {
      verifiedCommand = null;
      command.textContent = "Installation unavailable.";
      root.querySelector("[data-server-files]")?.remove();
      status.textContent = `${error.message} No installation command is enabled.`;
    }
  })();
}
