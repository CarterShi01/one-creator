import "@fontsource-variable/schibsted-grotesk";
import "@fontsource-variable/source-sans-3";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./styles.css";

const admissionFragment = new URLSearchParams(window.location.hash.replace(/^#/, ""));
if (window.location.pathname === "/" && ["bootstrap", "invite", "reset"].some((key) => admissionFragment.has(key))) {
  window.location.replace(`/app${window.location.hash}`);
}

const config = {
  primaryLabel: import.meta.env.VITE_PRIMARY_LABEL || "Start free",
  primaryUrl: import.meta.env.VITE_PRIMARY_URL || "/app",
  appUrl: import.meta.env.VITE_APP_URL || "/app",
  canonicalUrl: import.meta.env.VITE_CANONICAL_URL || "https://contextoctopus.com",
};

function configureLink(selector, href) {
  document.querySelectorAll(selector).forEach((link) => {
    link.href = href;
    link.removeAttribute("target");
    link.removeAttribute("rel");
  });
}

configureLink("[data-primary-link]", config.primaryUrl);
configureLink("[data-app-link]", config.appUrl);

document.querySelectorAll("[data-primary-label]").forEach((label) => {
  label.textContent = config.primaryLabel;
});
document.querySelector("[data-canonical]").href = `${config.canonicalUrl.replace(/\/$/, "")}/`;
document.querySelector("[data-year]").textContent = new Date().getFullYear();

const header = document.querySelector("[data-header]");
const nav = document.querySelector("[data-nav]");
const navToggle = document.querySelector("[data-nav-toggle]");

function closeNavigation() {
  navToggle.setAttribute("aria-expanded", "false");
  navToggle.setAttribute("aria-label", "Open navigation");
  nav.dataset.open = "false";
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
  if (event.key === "Escape") {
    closeNavigation();
    navToggle.focus();
  }
});

const onScroll = () => header.toggleAttribute("data-scrolled", window.scrollY > 18);
onScroll();
window.addEventListener("scroll", onScroll, { passive: true });

const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
const agents = [...document.querySelectorAll("[data-agent]")];
const activeAgent = document.querySelector("[data-active-agent]");
let activeIndex = 0;
let handoffTimer;

function showAgent(index, userInitiated = false) {
  activeIndex = index;
  agents.forEach((agent, current) => {
    const selected = current === index;
    agent.classList.toggle("is-active", selected);
    agent.setAttribute("aria-pressed", String(selected));
    agent.querySelector("small").textContent = selected ? "Working" : "Ready";
  });
  activeAgent.textContent = agents[index].dataset.agent;
  if (userInitiated) startAgentRotation();
}

function startAgentRotation() {
  window.clearInterval(handoffTimer);
  if (motionQuery.matches || document.hidden) return;
  handoffTimer = window.setInterval(() => {
    showAgent((activeIndex + 1) % agents.length);
  }, 4200);
}

agents.forEach((agent, index) => agent.addEventListener("click", () => showAgent(index, true)));
motionQuery.addEventListener("change", startAgentRotation);
document.addEventListener("visibilitychange", startAgentRotation);
startAgentRotation();
