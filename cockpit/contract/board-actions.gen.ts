// ⚠️ 生成物,**勿手改** —— 由 `tools/gen-cockpit-artifacts.py` 从 `brain-mcp/kernel/boundary/persona.py` 产出。
// 改这里不会改变 brain 的行为,只会让下一次 `--check` 报漂。
//
// 公网放行的看板**写**动作闭集,由 `persona.py::BOARD_WRITES` 映射而来
// (`kanban_X` → `board.X`,与 `panel/src/board.ts::boardActionToolCall` 的拼法同构)。
//
// 不放行的三件(ADR 0083 §3 **逐条判过**的安全裁决,不是缺口):
//   · `claim`  —— 认领是执行手的动作,人去 claim 会与 dispatcher 抢同一个 run;
//   · `sweep`  —— 家务原语,不是工作面;
//   · 改依赖边 —— 改图 = 改执行计划,风险等级完全不同。

export const BOARD_ACTIONS = [
  "board.block",
  "board.cancel",
  "board.comment",
  "board.complete",
  "board.priority",
  "board.reassign",
  "board.respond",
  "board.unblock",
] as const;
