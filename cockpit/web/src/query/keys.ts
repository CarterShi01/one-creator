export const queryKeys = {
  overview: ["overview"] as const,
  space: ["space"] as const,
  resource: (kind: string, id: string) => ["space-resource", kind, id] as const,
  automation: ["automation"] as const,
  knowledge: ["knowledge"] as const,
  desk: ["desk"] as const,
  system: ["system"] as const,
  roleMap: ["system", "role-map"] as const,
  createOptions: ["create-options"] as const,
};
