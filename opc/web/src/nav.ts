export type DomainKey = "projects" | "team" | "infra";
export type NavKey = "home" | DomainKey;

/** 左栏第二区的三个真相域(spec §2)。顺序固定,不随数据变。 */
export const DOMAINS: { key: DomainKey; label: string }[] = [
  { key: "projects", label: "项目" },
  { key: "team", label: "团队" },
  { key: "infra", label: "基础设施" },
];
