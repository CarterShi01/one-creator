import type { ReactNode } from "react";

export type NavigationIconName = "automation" | "bell" | "agent" | "projects" | "team" | "work" | "system" | "files" | "menu" | "account" | "logout" | "online" | "help" | "connection" | "more" | "settings";

/** One line weight for every glyph in the shell: 20px grid, 1.5 stroke, round joins. */
const glyphs: Readonly<Record<NavigationIconName, ReactNode>> = {
  automation: <><path d="M4.4 8.2a5.9 5.9 0 0 1 10.3-2.1l1.5 1.7M15.6 11.8a5.9 5.9 0 0 1-10.3 2.1l-1.5-1.7" /><path d="M16.3 4.4v3.5h-3.5M3.7 15.6v-3.5h3.5" /><circle cx="10" cy="10" r="1.3" /></>,
  bell: <><path d="M5.2 13.6V9.3a4.8 4.8 0 0 1 9.6 0v4.3l1.4 1.5H3.8Z" /><path d="M8.4 17a1.8 1.8 0 0 0 3.2 0" /></>,
  agent: <><rect x="4" y="7.4" width="12" height="8.6" rx="2.2" /><path d="M10 7.4V4.6M7.9 11.2v1.4M12.1 11.2v1.4M2.2 11v2.2M17.8 11v2.2" /><circle cx="10" cy="3.7" r=".9" /></>,
  projects: <path d="M3 6.4A1.4 1.4 0 0 1 4.4 5h3.2l1.7 1.9h6.3A1.4 1.4 0 0 1 17 8.3v6.3a1.4 1.4 0 0 1-1.4 1.4H4.4A1.4 1.4 0 0 1 3 14.6Z" />,
  team: <><circle cx="7.6" cy="7.4" r="2.5" /><path d="M3.2 16.2c.4-2.7 2.1-4.2 4.4-4.2s4 1.5 4.4 4.2" /><path d="M13 5.3a2.3 2.3 0 0 1 0 4.4M14.4 12.2c1.4.5 2.2 1.8 2.5 3.7" /></>,
  work: <><path d="m3.6 5.9 1.3 1.3 2.3-2.5M3.6 10.6l1.3 1.3 2.3-2.5" /><path d="M10 6.1h6.4M10 10.8h6.4M10 15.2h6.4M4 15.2h2.6" /></>,
  system: <><path d="M3.6 6h6.2M14.4 6h2M3.6 10h1.6M9.8 10h6.6M3.6 14h7.2M15.4 14h1" /><circle cx="12.1" cy="6" r="1.9" /><circle cx="7.5" cy="10" r="1.9" /><circle cx="13.1" cy="14" r="1.9" /></>,
  files: <><path d="M5.4 3.6h5.8l3.4 3.5v8a1.3 1.3 0 0 1-1.3 1.3H5.4a1.3 1.3 0 0 1-1.3-1.3V4.9a1.3 1.3 0 0 1 1.3-1.3Z" /><path d="M11 3.8v3.4h3.4" /></>,
  menu: <path d="M3.5 6h13M3.5 10h13M3.5 14h13" />,
  account: <><circle cx="10" cy="7.4" r="3" /><path d="M4 16.6c.8-3 3.1-4.6 6-4.6s5.2 1.6 6 4.6" /></>,
  logout: <><path d="M8.2 4H5.6A1.6 1.6 0 0 0 4 5.6v8.8A1.6 1.6 0 0 0 5.6 16h2.6" /><path d="m12.4 6.6 3.4 3.4-3.4 3.4M15.8 10H8.2" /></>,
  online: <><path d="M3.4 8.4a9.6 9.6 0 0 1 13.2 0M5.9 11.1a6 6 0 0 1 8.2 0M8.3 13.7a2.6 2.6 0 0 1 3.4 0" /><circle cx="10" cy="16" r=".6" /></>,
  help: <><circle cx="10" cy="10" r="6.8" /><path d="M7.9 8.1a2.2 2.2 0 1 1 3.3 1.9c-.8.5-1.2.9-1.2 1.8" /><circle cx="10" cy="14.1" r=".5" /></>,
  settings: <><circle cx="10" cy="10" r="2.4" /><path d="M10 2.9v2M10 15.1v2M2.9 10h2M15.1 10h2M5 5l1.4 1.4M13.6 13.6 15 15M5 15l1.4-1.4M13.6 6.4 15 5" /></>,
  connection: <><path d="M8.6 11.4a3 3 0 0 0 4.2 0l2.6-2.6a3 3 0 0 0-4.2-4.2l-.9.9" /><path d="M11.4 8.6a3 3 0 0 0-4.2 0l-2.6 2.6a3 3 0 0 0 4.2 4.2l.9-.9" /></>,
  more: <><circle cx="4.6" cy="10" r=".9" /><circle cx="10" cy="10" r=".9" /><circle cx="15.4" cy="10" r=".9" /></>,
};

export function NavigationIcon({ name }: { readonly name: NavigationIconName }) {
  return <svg className="oc-icon" aria-hidden="true" viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">{glyphs[name]}</svg>;
}
