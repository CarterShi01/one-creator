export const CLIENT_STATE_OWNERS = ["app-session", "preferences", "workspace-ui"] as const;
export type ClientStateOwner = (typeof CLIENT_STATE_OWNERS)[number];

export const STATE_BOUNDARY_VERSION = 1 as const;

export const STATE_OWNERSHIP = {
  "command-palette-open": "app-session",
  "global-app-overlay": "app-session",
  theme: "preferences",
  density: "preferences",
  "context-nav-collapsed": "preferences",
  "tree-expanded": "workspace-ui",
  "detail-pane-size": "workspace-ui",
  "current-object": "url",
  "server-resource": "query",
  "form-draft": "component",
  "platform-capability": "platform",
} as const;

export type StateField = keyof typeof STATE_OWNERSHIP;
export type StateOwner = (typeof STATE_OWNERSHIP)[StateField];
