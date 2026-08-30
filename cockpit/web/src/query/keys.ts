export const queryKeys = {
  overview: ["overview"] as const,
  work: ["work"] as const,
  workItem: (id: string) => ["work-item", id] as const,
  run: (board: string, cardId: number) => ["run", board, cardId] as const,
  space: ["space"] as const,
  resource: (kind: string, id: string) => ["space-resource", kind, id] as const,
  automation: ["automation"] as const,
  knowledge: ["knowledge"] as const,
  desk: ["desk"] as const,
  system: ["system"] as const,
  roleMap: ["system", "role-map"] as const,
  createOptions: ["create-options"] as const,
};
