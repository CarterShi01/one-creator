const config = {
  primaryLabel: import.meta.env.VITE_PRIMARY_LABEL || "Start free",
  primaryUrl: import.meta.env.VITE_PRIMARY_URL || "/console?intent=create-cockpit",
  consoleUrl: import.meta.env.VITE_CONSOLE_URL || "/console",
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
configureLink("[data-console-link]", config.consoleUrl);

document.querySelectorAll("[data-primary-label]").forEach((label) => {
  label.textContent = config.primaryLabel;
});
document.querySelector("[data-canonical]").href = `${config.canonicalUrl.replace(/\/$/, "")}/`;
document.querySelector("[data-year]").textContent = new Date().getFullYear();

async function reflectAccountState() {
  try {
    const principalResponse = await fetch("/api/me", {
      credentials: "same-origin",
      headers: { accept: "application/json" },
    });
    if (!principalResponse.ok) return;
    const principal = await principalResponse.json();
    if (!principal.authed) return;

    document.querySelectorAll("[data-signed-out-link]").forEach((link) => {
      link.hidden = true;
    });
    document.querySelectorAll("[data-account-link]").forEach((link) => {
      link.hidden = false;
    });
    document.querySelectorAll("[data-console-link]").forEach((link) => {
      link.textContent = "Console";
    });

    const response = await fetch("/api/home", {
      credentials: "same-origin",
      headers: { accept: "application/json" },
    });
    if (!response.ok) return;
    const home = await response.json();
    const accountLabel = home.account?.display_name || home.account?.email || "Account";
    document.querySelectorAll("[data-account-name]").forEach((label) => {
      label.textContent = accountLabel;
    });
    document.querySelectorAll("[data-account-link]").forEach((link) => {
      link.setAttribute("aria-label", `${accountLabel} — open Console`);
    });
    document.querySelectorAll("[data-account-avatar]").forEach((avatar) => {
      avatar.textContent = accountLabel.trim().slice(0, 1).toUpperCase() || "A";
    });
    document.querySelectorAll("[data-account-note]").forEach((note) => {
      note.textContent = `Signed in as ${accountLabel}. Your work stays private in your Cockpit.`;
    });

    const instances = Array.isArray(home.instances) ? home.instances : [];
    const primary = instances.find((instance) => instance.id === home.primary_instance_id)
      ?? instances[0] ?? null;
    const ready = primary?.status === "ready";
    const primaryUrl = ready ? (primary.cockpit_path || "/cockpit")
      : primary ? config.consoleUrl : config.primaryUrl;
    const primaryLabel = ready ? "Open Cockpit" : primary ? "Finish setup" : "Set up Cockpit";
    configureLink("[data-primary-link]", primaryUrl);
    document.querySelectorAll("[data-primary-label]").forEach((label) => {
      label.textContent = primaryLabel;
    });
  } catch {
    // The public website remains useful while account status is unavailable.
  }
}

void reflectAccountState();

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

const agents = [...document.querySelectorAll("[data-agent]")];
const activeAgent = document.querySelector("[data-active-agent]");

function showAgent(index) {
  agents.forEach((agent, current) => {
    const selected = current === index;
    agent.classList.toggle("is-active", selected);
    agent.setAttribute("aria-pressed", String(selected));
    agent.querySelector("small").textContent = selected ? "Working" : "Ready";
  });
  activeAgent.textContent = agents[index].dataset.agent;
}

agents.forEach((agent, index) => agent.addEventListener("click", () => showAgent(index)));
