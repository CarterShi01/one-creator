// ⚠️ 生成物,**勿手改** —— 由 `tools/gen-cockpit-artifacts.py` 从 brain 真相源产出。
// 改这里不会改变 brain 的行为,只会让下一次 `--check` 报漂。
//
// `BRAIN_PANEL_SURFACE` = 一个**被攻陷的公网 panel 进程**最多能调到的 brain 工具集
// (`persona.py::PANEL_SURFACE`)= panel 的**爆炸半径**。
//
// ⚠️ 原注释还有一句「它不等于『LLM 本轮能拿到什么』—— 后者由 BOT_TOOLS +
// 每轮 compileToolManifest 决定,永远更窄」。**ADR 0088 后那句作废**:
// panel 侧的 Function Calling 编排器整体退役,**不再有第二层更窄的模型工具面**。
// 这个集合现在就是唯一的那一层,也就是说它必须真的收窄到 panel 用得着的那些。

export const BRAIN_PANEL_SURFACE = [
  "agent_run_approve",
  "agent_run_cancel",
  "agent_run_clarify",
  "agent_run_message",
  "agent_run_observe",
  "agent_run_start",
  "agent_run_status",
  "approval_prepare",
  "architecture_impact",
  "architecture_locate",
  "architecture_map",
  "area_upsert",
  "cron_get",
  "cron_run_output",
  "cron_runs",
  "cron_status",
  "goal_upsert",
  "hand_issue",
  "hand_list",
  "hand_revoke",
  "kanban_block",
  "kanban_cancel",
  "kanban_card",
  "kanban_comment",
  "kanban_complete",
  "kanban_priority",
  "kanban_reassign",
  "kanban_subgraph",
  "kanban_unblock",
  "memory_cache_pull",
  "memory_doc_read",
  "memory_doc_write",
  "memory_find",
  "memory_unit_list",
  "memory_unit_open",
  "memory_write",
  "notebook_capture",
  "project_upsert",
  "recall_notebook",
  "record_append",
  "session_append_turn",
  "session_create",
  "session_delete",
  "session_get",
  "session_list",
  "team_draft_apply",
  "team_draft_create",
  "team_draft_decide",
  "team_draft_get",
  "team_draft_list",
  "team_upsert",
  "user_activate",
  "user_authenticate",
  "user_projects",
  "user_session_check",
  "workitem_accept",
  "workitem_create",
  "workitem_get",
  "workitem_list",
] as const;

export const BRAIN_SURFACE_REVISION = "sha256:6c7c24520b07a2245308cc8ad4ee5c41655180eb76b3a28253f35a8ecc55e5b6";
