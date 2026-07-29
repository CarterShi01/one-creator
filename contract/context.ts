export interface DynamicContextRef {
  ref: string;
  content_type?: string;
  truncated?: boolean;
  unresolved_ref_count?: number;
}

export interface DynamicContextBundle {
  refs: DynamicContextRef[];
  prompt: string;
  unavailable?: boolean;
}
