export interface ProjectCreateRequest {
  slug: string;
  title: string;
  content: string;
  parent?: string;
  types: string[];
  tags: string[];
}

export interface ProjectCreateResponse {
  id: string;
  slug: string;
  state: "applied";
}
