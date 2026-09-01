export const queryKeys = {
  probe: {
    all: ["deployment-probe"] as const,
    health: () => ["deployment-probe", "health"] as const,
    principal: () => ["deployment-probe", "principal"] as const,
  },
};
