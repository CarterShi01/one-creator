import type { TeamGraphVersion } from "./team-tree";

export interface TypedProject {
  readonly slug: string;
  readonly title: string;
  readonly revision: number;
  readonly status: string;
  readonly types: readonly string[];
}

export interface ProjectTypeEntry {
  readonly key: string;
  readonly title: string;
  readonly description: string;
  readonly role_ref: string;
  readonly origin: "builtin" | "captured" | "missing";
  readonly status: "resolved" | "missing";
  readonly usage: "builtin-type" | "in-use" | "role-candidate";
  readonly graph_version: TeamGraphVersion | null;
  readonly skills: readonly string[];
  readonly compatible_harnesses: readonly string[];
  readonly projects: readonly TypedProject[];
}

export interface ProjectTypeCatalog {
  readonly schema: "oc.project-types/1";
  readonly entries: readonly ProjectTypeEntry[];
  readonly projects: readonly TypedProject[];
}
