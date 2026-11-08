const schema = "oc.server-acquisition/1";
const origins = new Set(["https://oc.enjoyapier.cloud", "https://contextoctopus.com", "https://www.contextoctopus.com"]);
const digest = /^[a-f0-9]{64}$/;

export function validateServerCatalog(value) {
  if (!value || value.schema !== schema || !["available", "unavailable"].includes(value.status) ||
      value.cloud?.status !== "coming-soon" || !origins.has(value.official_origin)) {
    throw new Error("Invalid Linux server catalog");
  }
  if (value.status === "unavailable") {
    if (typeof value.reason !== "string" || !value.reason || value.command !== null ||
        value.version !== null || value.installer !== null || value.release !== null || value.bootstrap !== null) {
      throw new Error("Unavailable server catalog cannot advertise an installer");
    }
    return value;
  }
  if (!/^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/.test(value.version) || value.reason !== null ||
      value.command !== `curl -fsSL ${value.official_origin}/install.sh | bash` ||
      !digest.test(value.installer?.sha256) || !digest.test(value.release?.sha256) ||
      !digest.test(value.bootstrap?.sha256) || !Number.isSafeInteger(value.installer.size) ||
      value.installer.size <= 0 || value.installer.size > 1024 * 1024 ||
      !Number.isSafeInteger(value.bootstrap.size) || value.bootstrap.size <= 0 || value.bootstrap.size > 64 * 1024) {
    throw new Error("Invalid verified Linux installation metadata");
  }
  for (const [artifact, filename] of [
    [value.installer, `contextoctopus-installer-${value.version}`],
    [value.release, `contextoctopus-personal-${value.version}.tar.gz`],
  ]) {
    const url = new URL(artifact.url);
    const prefix = url.hostname === "oc.enjoyapier.cloud" ? "/releases/personal/" : "/personal/";
    if (url.protocol !== "https:" || !["oc.enjoyapier.cloud", "releases.contextoctopus.com"].includes(url.hostname) ||
        url.username || url.password || url.search || url.hash || (url.port && url.port !== "443") ||
        url.pathname !== `${prefix}${value.version}/${filename}` || artifact.url !== url.origin + url.pathname) {
      throw new Error("Linux files must use the immutable official publication");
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
    <p class="server-status" data-server-status role="status">${available ? `Personal ${escapeHtml(catalog.version)} · verified official files · no download sign-in.` : escapeHtml(catalog.reason)}</p>
    ${available ? `<noscript><p>Select and copy the command above, or download the verified installer directly.</p></noscript><details class="download-integrity" data-server-files><summary>Fixed-version files &amp; verification</summary><p><a href="${escapeHtml(catalog.installer.url)}">Download installer</a> · <a href="${escapeHtml(catalog.release.url)}">Download signed release</a></p><code>SHA-256 ${catalog.installer.sha256}</code></details>` : ""}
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
      status.textContent = "Copied. Run it in an interactive SSH terminal on your Linux server.";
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
