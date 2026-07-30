export const PROJECT_CATEGORY_VALUES = ["os", "venture", "knowledge", "growth", "ops", "lab"] as const;

export interface ProjectCreateRequest {
  slug: string;
  title: string;
  content: string;
  area: string;
  goals: string[];
  category: (typeof PROJECT_CATEGORY_VALUES)[number];
  division?: string;
}

export interface ProjectCreateResponse {
  id: string;
  slug: string;
  state: "applied";
}
