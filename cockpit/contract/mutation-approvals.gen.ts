// ⚠️ 生成物,**勿手改** —— 由 `tools/gen-cockpit-artifacts.py` 从 brain 真相源产出。
// 改这里不会改变 brain 的行为,只会让下一次 `--check` 报漂。
//
// 需要 durable approval triplet 的 mutation tool 闭集,由
// `.gen/domain-capabilities.v1.json::indexes.mutations_by_name[*].approval` 派生。
// Panel 只负责把 `approval_prepare` 返回的三元组透传给这些工具;是否允许调用仍由
// Brain MCP 的 persona/surface 与 mutation_contract 决定。

export const EXPLICIT_CONFIRMATION_TOOLS = [
  "area_upsert",
  "focus_update",
  "goal_upsert",
  "memory_ingest_adr",
  "memory_write",
  "project_archive",
  "project_intent_accept",
  "project_intent_archive",
  "project_intent_create",
  "project_intent_link",
  "project_intent_patch",
  "project_intent_reject",
  "project_intent_set_links",
  "project_intent_supersede",
  "project_pause",
  "project_resume",
  "project_upsert",
  "resource_upsert",
  "role_upsert",
  "team_upsert",
  "workitem_abandon",
  "workitem_accept",
  "workitem_cancel",
  "workitem_create",
  "workitem_update",
] as const;

export type ExplicitConfirmationTool = (typeof EXPLICIT_CONFIRMATION_TOOLS)[number];
export const MUTATION_APPROVALS_REVISION = "sha256:f28c47859f81e79d35f4acc203fdb9f81bbedc7b9db8a1ea03262c6f3293620c";
