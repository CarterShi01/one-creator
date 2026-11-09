/** Query keys for the official Account area (subset of the former workspace `queryKeys.home`). */
export const queryKeys = {
  home: {
    all: ["home"] as const,
    current: () => ["home", "current"] as const,
    catalog: () => ["home", "catalog"] as const,
    installOptions: () => ["home", "install-options"] as const,
  },
};
