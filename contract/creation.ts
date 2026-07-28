import type { WorkItemCreateLabels } from "./work-item.js";

export type CreationKind = "work-item" | "project";

export const PROJECT_CATEGORY_VALUES = ["os", "venture", "knowledge", "growth", "ops", "lab"] as const;

export interface WorkItemCreationDraft {
  title?: string;
  objective?: string;
  project_ref?: string;
  goal_refs?: string[];
  assigned_agent_ref?: string;
  success_criteria?: string[];
  constraints?: string[];
  labels?: Partial<WorkItemCreateLabels>;
}

export interface ProjectCreationDraft {
  slug?: string;
  title?: string;
  content?: string;
  area?: string;
  goals?: string[];
  category?: (typeof PROJECT_CATEGORY_VALUES)[number];
  division?: string;
}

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

export type CreationDraft = WorkItemCreationDraft | ProjectCreationDraft;

export interface CreationStepRequest {
  kind: CreationKind;
  draft?: CreationDraft;
  /** Initial idea or a free-text answer to the current question. */
  message?: string;
  /** Present when the answer came from one of the server-provided choices. */
  field?: string;
  answer?: string | string[];
}

export interface CreationOption {
  value: string;
  label: string;
  description?: string;
}

export interface CreationQuestion {
  field: string;
  prompt: string;
  input: "text" | "textarea" | "single" | "multi";
  options?: CreationOption[];
}

export type CreationStepResult =
  | {
      type: "creation_question";
      kind: CreationKind;
      draft: CreationDraft;
      question: CreationQuestion;
    }
  | {
      type: "creation_ready";
      kind: CreationKind;
      draft: CreationDraft;
    };
