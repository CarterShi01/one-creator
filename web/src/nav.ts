export type DomainKey = "projects" | "team" | "infra";
/** 真相域之外的页(不投影快照、永不挂徂标)。 */
export type GuideKey = "onboarding";
export type NavKey = "home" | DomainKey | GuideKey;

/** 左栏第二区的三个真相域(spec §2)。顺序固定,不随数据变。 */
export const DOMAINS: { key: DomainKey; label: string }[] = [
  { key: "projects", label: "项目" },
  { key: "team", label: "团队" },
  { key: "infra", label: "基础设施" },
];

/**
 * 第三区。**它不能归到真相域里** —— 域徂标只回答"有几条需要你"
 * (见 `attention.ts`),而这一区是路径、永远无异常。混进去会把徂标的语义弄脏。
 */
export const GUIDES: { key: GuideKey; label: string; hint: string }[] = [
  { key: "onboarding", label: "接入", hint: "怎么上手" },
];
