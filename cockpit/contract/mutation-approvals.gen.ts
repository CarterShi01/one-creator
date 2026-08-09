// ⚠️ 生成物,**勿手改** —— 由 `tools/gen-cockpit-artifacts.py` 从 brain 真相源产出。
// 改这里不会改变 brain 的行为,只会让下一次 `--check` 报漂。
//
// 需要 durable approval triplet 的 mutation tool 闭集,由
// `.gen/domain-capabilities.v1.json::indexes.mutations_by_name[*].approval` 派生。
// Panel 只负责把 `approval_prepare` 返回的三元组透传给这些工具;是否允许调用仍由
// Brain MCP 的 persona/surface 与 mutation_contract 决定。

export const EXPLICIT_CONFIRMATION_TOOLS = [
  "area_upsert",
  "goal_upsert",
  "memory_ingest_adr",
  "memory_write",
  "project_upsert",
  "team_upsert",
  "workitem_abandon",
  "workitem_accept",
  "workitem_cancel",
  "workitem_create",
  "workitem_update",
] as const;

export type ExplicitConfirmationTool = (typeof EXPLICIT_CONFIRMATION_TOOLS)[number];
export const MUTATION_APPROVALS_REVISION = "sha256:0a0d89b94887fc39880c9730ee9cf5720d29e46d0922e4f68099bac64b195700";
