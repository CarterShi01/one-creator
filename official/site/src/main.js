import { platformHint, renderDownloads } from "./download-view.js";
import { validateReleaseDescriptor } from "./release-contract.js";
import { wireAgentInstruction, wireInstanceForm } from "./workspace-url.js";
import { wireServerInstall } from "./server-install.js";
import release from "../downloads/release.json";

validateReleaseDescriptor(release);

const canonicalUrl = import.meta.env.VITE_CANONICAL_URL || "https://contextoctopus.com";
document.querySelector("[data-canonical]").href = `${canonicalUrl.replace(/\/$/, "")}/`;
document.querySelector("[data-year]").textContent = new Date().getFullYear();
document.querySelector("[data-platform-hint]").textContent =
  platformHint(navigator.userAgentData?.platform || navigator.platform, navigator.userAgent);

async function reflectAccountState() {
  try {
    // The official session probe: 200 means signed in to the official Account,
    // anything else (401 anonymous, 404 disabled, network failure) leaves the label alone.
    const response = await fetch("/api/home", { credentials: "same-origin", headers: { accept: "application/json" } });
    if (response.status !== 200) return;
    // Account status is secondary. It never changes or hides the download actions.
    document.querySelectorAll("[data-account-label]").forEach((label) => {
      label.textContent = "My account";
    });
  } catch {
    // Download and direct Workspace access do not depend on official account availability.
  }
}

async function refreshDownloads() {
  const status = document.querySelector("[data-download-status]");
  try {
    const response = await fetch("/downloads/catalog.json", { credentials: "omit", cache: "no-store",
      headers: { accept: "application/json" } });
    if (!response.ok) throw new Error("Catalog unavailable");
    const catalog = await response.json();
    validateReleaseDescriptor(catalog);
    if (catalog.schemaVersion !== release.schemaVersion || catalog.product !== release.product || catalog.version !== release.version ||
        catalog.channel !== release.channel || catalog.label !== release.label ||
        !Array.isArray(catalog.artifacts) || catalog.artifacts.length !== 3 ||
        catalog.artifacts.some((artifact, index) => Object.entries(release.artifacts[index]).some(([key, value]) => artifact[key] !== value) ||
          typeof artifact.available !== "boolean" ||
          (artifact.available ? artifact.url !== `/downloads/oc/${catalog.version}/${artifact.filename}` :
            artifact.url !== null || !["artifact-missing", "artifact-invalid"].includes(artifact.unavailableReason)))) {
      throw new Error("Invalid release catalog");
    }
    document.querySelector("[data-download-grid]").innerHTML = renderDownloads(catalog);
    const available = catalog.artifacts.filter((artifact) => artifact.available).length;
    status.textContent = available === 3 ? "All three installers verified · direct downloads · no sign-in." :
      available ? "Some installers are unavailable. Only verified files can be downloaded." :
        "Installers are unavailable on this host. No download has been published.";
  } catch {
    document.querySelectorAll("[data-native-download]").forEach((link) => {
      const notice = document.createElement("span");
      notice.className = "download-unavailable";
      notice.textContent = "Download unavailable";
      link.replaceWith(notice);
    });
    status.textContent = "Cannot verify the public release catalog. Downloads are unavailable; please try again later.";
  }
}

void reflectAccountState();
void refreshDownloads();
wireInstanceForm(document);
wireAgentInstruction(document);
void wireServerInstall(document);

const nav = document.querySelector("[data-nav]");
const navToggle = document.querySelector("[data-nav-toggle]");
function closeNavigation({ restoreFocus = false } = {}) {
  const wasOpen = navToggle.getAttribute("aria-expanded") === "true";
  navToggle.setAttribute("aria-expanded", "false");
  navToggle.setAttribute("aria-label", "Open navigation");
  nav.dataset.open = "false";
  if (restoreFocus && wasOpen) navToggle.focus();
}
navToggle.addEventListener("click", () => {
  const open = navToggle.getAttribute("aria-expanded") === "true";
  navToggle.setAttribute("aria-expanded", String(!open));
  navToggle.setAttribute("aria-label", open ? "Open navigation" : "Close navigation");
  nav.dataset.open = String(!open);
});
nav.addEventListener("click", (event) => {
  if (event.target instanceof HTMLAnchorElement) closeNavigation();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeNavigation({ restoreFocus: true });
});
document.addEventListener("pointerdown", (event) => {
  if (!nav.contains(event.target) && !navToggle.contains(event.target)) closeNavigation();
});
