import { bi } from "./bilingual.js";
import { detectPlatform, recommendedArtifact, renderDownloads } from "./download-view.js";
import { reveal, startLanguage } from "./i18n.js";
import { validateReleaseDescriptor } from "./release-contract.js";
import { wireServerInstall } from "./server-install.js";
import { forgetSession, rememberSession, sessionExpected } from "./session-hint.js";
import release from "../downloads/release.json";

validateReleaseDescriptor(release);
startLanguage();

const canonicalUrl = import.meta.env.VITE_CANONICAL_URL || "https://contextoctopus.com";
document.querySelector("[data-canonical]").href = `${canonicalUrl.replace(/\/$/, "")}/`;
document.querySelector("[data-year]").textContent = new Date().getFullYear();

// A signed-in person's home is their own OC, not this introduction. A link that
// names a part of this page (for example #downloads) is honoured as written.
const arrivedForThisPage = window.location.hash.length > 1;
async function enterAccount() {
  let signedIn = false;
  try {
    const response = await fetch("/api/home", { credentials: "same-origin", headers: { accept: "application/json" } });
    signedIn = response.status === 200;
  } catch {
    // The introduction and the downloads never depend on the account service.
  }
  if (!signedIn) {
    forgetSession();
    reveal();
    return;
  }
  rememberSession();
  // The path check keeps a misrouted edge from sending the visitor round in circles.
  if (!arrivedForThisPage && window.location.pathname !== "/account") {
    window.location.replace("/account");
    return;
  }
  for (const link of document.querySelectorAll("[data-account-link]")) link.innerHTML = bi("My OC", "我的 OC");
  reveal();
}
// Only someone who was signed in last time waits for the answer; everyone else sees the page at once.
if (!sessionExpected() || arrivedForThisPage) reveal();
void enterAccount();

const hero = document.querySelector("[data-hero-download]");
const heroLabel = document.querySelector("[data-hero-download-label]");
const heroNote = document.querySelector("[data-hero-note]");

async function detectVisitor() {
  let architecture = "";
  try {
    architecture = (await navigator.userAgentData?.getHighEntropyValues?.(["architecture"]))?.architecture || "";
  } catch {
    // Most browsers do not say; the page then offers the common choice and explains it.
  }
  const visitor = detectPlatform(navigator.userAgentData?.platform || navigator.platform, navigator.userAgent, architecture);
  // An iPad presents itself as a Mac; only a touch screen tells them apart.
  return visitor.os === "macos" && navigator.maxTouchPoints > 1 ? { os: "mobile", arch: null } : visitor;
}

function resetHero() {
  hero.setAttribute("href", "#downloads");
  hero.removeAttribute("download");
  heroLabel.innerHTML = bi("Download OC", "下载 OC");
}

function presentForVisitor(catalog, visitor) {
  resetHero();
  if (visitor.os === "mobile") {
    heroNote.innerHTML = bi("OC runs on Mac and Windows computers. Open this page on your computer to download it.",
      "OC 运行在 Mac 和 Windows 电脑上，请在电脑上打开本页下载。");
    return;
  }
  if (visitor.os === "linux") {
    hero.setAttribute("href", "#linux-headless");
    heroLabel.innerHTML = bi("Get OC", "获取 OC");
    heroNote.innerHTML = bi("For Linux, prepare your own server and public address in the deployment guide. This is not local Agent hosting. The desktop app is for Mac and Windows.",
      "Linux 请在部署向导中准备自己的服务器与公网地址；这不是本机 Agent 托管。桌面应用支持 Mac 和 Windows。");
    return;
  }
  const artifact = recommendedArtifact(catalog, visitor);
  if (!artifact) return;
  const row = document.querySelector(`[data-download-platform="${artifact.platform}"][data-download-arch="${artifact.arch}"]`);
  row?.setAttribute("data-recommended", "");
  hero.setAttribute("href", artifact.url);
  hero.setAttribute("download", artifact.filename);
  const name = artifact.platform === "macos" ? "Mac" : "Windows";
  heroLabel.innerHTML = bi(`Download for ${name}`, `下载 ${name} 版`);
  heroNote.innerHTML = artifact.platform === "macos" && !visitor.arch
    ? bi('Free. For Macs with an Apple chip, 2020 and later. <a href="#downloads">Other downloads</a>',
      '免费。适用于 Apple 芯片的 Mac（2020 年及以后）。<a href="#downloads">其他版本</a>')
    : bi('Free. No sign-up to download. <a href="#downloads">Other downloads</a>',
      '免费。下载无需注册。<a href="#downloads">其他版本</a>');
}

// The page was built with one release. Downloads stay offered only while the
// live catalog says exactly the same thing; anything else withdraws the links.
async function refreshDownloads() {
  const grid = document.querySelector("[data-download-grid]");
  const status = document.querySelector("[data-download-status]");
  try {
    // Product acquisition is intentionally credential-free. The outer website
    // admission cookie is not forwarded to catalog or artifact endpoints.
    const response = await fetch("/downloads/catalog.json", { credentials: "omit", cache: "no-store",
      headers: { accept: "application/json" } });
    if (!response.ok) throw new Error("Catalog unavailable");
    const catalog = await response.json();
    validateReleaseDescriptor(catalog);
    if (catalog.schemaVersion !== release.schemaVersion || catalog.product !== release.product || catalog.version !== release.version ||
        catalog.channel !== release.channel || catalog.label !== release.label || catalog.scope !== release.scope ||
        !Array.isArray(catalog.artifacts) || catalog.artifacts.length !== release.artifacts.length ||
        catalog.artifacts.some((artifact, index) => Object.entries(release.artifacts[index]).some(([key, value]) =>
          key !== "available" && artifact[key] !== value) ||
          typeof artifact.available !== "boolean" ||
          (artifact.available ? artifact.url !== `/downloads/oc/${catalog.version}/${artifact.filename}` :
            artifact.url !== null || !["artifact-missing", "artifact-invalid"].includes(artifact.unavailableReason)))) {
      throw new Error("Invalid release catalog");
    }
    grid.innerHTML = renderDownloads(catalog);
    status.textContent = "";
    presentForVisitor(catalog, await detectVisitor());
  } catch {
    for (const link of document.querySelectorAll("[data-native-download]")) {
      const notice = document.createElement("span");
      notice.className = "dl-unavailable";
      notice.innerHTML = bi("Not available right now", "暂时无法下载");
      link.replaceWith(notice);
    }
    resetHero();
    status.innerHTML = bi("Downloads cannot be confirmed right now. Please try again in a few minutes.",
      "暂时无法确认下载文件，请过几分钟再试。");
  }
}

void refreshDownloads();
void wireServerInstall(document);
