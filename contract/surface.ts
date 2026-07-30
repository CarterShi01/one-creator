export const NAV_KEYS = [
  "home",
  "runs",
  "task",
  "run",
  "records",
  "map",
  "goals",
  "projects",
  "team",
  "infra",
  "onboarding",
] as const;

export type DomainKey = "goals" | "projects" | "team" | "infra";
export type LifecycleKey = "home" | "runs" | "records";
export type GuideKey = "onboarding";
export type NavKey = (typeof NAV_KEYS)[number];
