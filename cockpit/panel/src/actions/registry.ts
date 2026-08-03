/**
 * L1 行动目录的**校验与投影** —— 目录本体在 `contract/action-flow.ts::ACTION_FLOW_CATALOG`。
 *
 * 为什么校验在这里而不在契约层:出口契约要断言"commits 必须是既有 L0 **写**工具",
 * 而 L0 工具表(`BOT_TOOLS`)住在 panel —— 只有这里同时看得到两张表。
 *
 * ## 防菜单地狱(action-plane §3.4)
 *
 * 行动会持续增加,这是最大的长期风险。三道闸:
 * ① `affinity` 视图亲和排序(见 `rankActionFlows`);
 * ② 频次排序**算在私域**(receipts 里有真实频次;cockpit 不持久化用户偏好,别放浏览器本地);
 * ③ 目录是构建期闭集,运行时不可增删改。
 */

import {
  ACTION_FLOW_CATALOG,
  assertActionFlows,
  rankActionFlows,
  type ActionFlowDescriptor,
} from "../../../contract/action-flow.js";
import type { NavKey } from "../../../contract/surface.js";
import type { SemanticAudience } from "../../../contract/semantic.js";
import { BOT_TOOLS } from "../bot/tools/registry.js";

const KNOWN_TOOL_IDS = new Set(BOT_TOOLS.map((tool) => tool.id));
const WRITE_TOOL_IDS = new Set(
  BOT_TOOLS.filter((tool) => tool.effect === "write").map((tool) => tool.id),
);

// 模块加载即校验 —— 出口契约漏了要在**进程起不来**时发现,
// 不是在用户点完之后发现"什么都没落盘"。
assertActionFlows(ACTION_FLOW_CATALOG, KNOWN_TOOL_IDS, WRITE_TOOL_IDS);

export { ACTION_FLOW_CATALOG as ACTION_FLOWS };

export function actionFlowsFor(
  audience: SemanticAudience,
  view: NavKey | null,
): ActionFlowDescriptor[] {
  return rankActionFlows(ACTION_FLOW_CATALOG, audience, view);
}

export function actionFlowById(
  id: string,
  audience: SemanticAudience,
): ActionFlowDescriptor | null {
  const flow = ACTION_FLOW_CATALOG.find((item) => item.id === id);
  if (!flow) return null;
  // 不给存在性 oracle:partner 问 founder-only 的行动,回"没有"而不是"无权"。
  return flow.audiences.includes(audience) ? flow : null;
}
