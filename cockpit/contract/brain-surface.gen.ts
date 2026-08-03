// ⚠️ 生成物,**勿手改** —— 由 `tools/gen-cockpit-artifacts.py` 从 `brain-mcp/gate/persona.py` 产出。
// 改这里不会改变 brain 的行为,只会让下一次 `--check` 报漂。
//
// `BRAIN_BOT_SURFACE` = 一个**被攻陷的公网 panel 进程**最多能调到的 brain 工具集
// (`persona.py::BOT_SURFACE`)。它不等于「LLM 本轮能拿到什么」—— 后者由
// `BOT_TOOLS` + 每轮 `compileToolManifest` 决定,永远更窄。

export const BRAIN_BOT_SURFACE = [
  "area_upsert",
  "context_read",
  "cron_get",
  "cron_run_output",
  "cron_runs",
  "cron_status",
  "goal_upsert",
  "kanban_block",
  "kanban_cancel",
  "kanban_card",
  "kanban_comment",
  "kanban_complete",
  "kanban_priority",
  "kanban_reassign",
  "kanban_subgraph",
  "kanban_unblock",
  "memory_write",
  "notebook_capture",
  "profile_ask",
  "project_upsert",
  "recall_notebook",
  "record_append",
  "team_upsert",
  "workitem_accept",
  "workitem_create",
  "workitem_get",
  "workitem_list",
] as const;

export const BRAIN_SURFACE_REVISION = "sha256:65e8f6e76327d894d11a2895cb3de2879f9e69744f8a6beef514e76adcbc5ca6";
