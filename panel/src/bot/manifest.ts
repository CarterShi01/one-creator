import type { BotContext } from "../../../contract/consult.js";
import type { BotRunSurface } from "../../../contract/bot-run.js";
import type { SemanticAudience } from "../../../contract/semantic.js";
import type { ToolDescriptor } from "../../../contract/bot-tool.js";
import type { SemanticCatalog } from "../semantic/catalog.js";
import { searchSemanticCatalog } from "../semantic/search.js";
import { BOT_TOOLS } from "./tools/registry.js";

export type BotIntentHint = "ask" | "change" | "delegate" | "manage-infra";

const HINT_TOOLS: Record<BotIntentHint, readonly string[]> = {
  ask: [
    "context.read",
    "profile.ask",
    "ui.navigate",
    "ui.select-object",
    "ui.apply-filter",
    "ui.reveal-evidence",
  ],
  change: [
    "declaration.upsert",
    "context.read",
    "ui.select-object",
    "ui.navigate",
  ],
  delegate: [
    "workitem.create",
    "context.read",
    "ui.select-object",
    "ui.navigate",
  ],
  "manage-infra": [
    "infra.manage",
    "context.read",
    "ui.select-object",
    "ui.navigate",
  ],
};

function surfaceId(context?: BotContext): string {
  return `surface.cockpit.${context?.view ?? "home"}`;
}

export function compileToolManifest(
  catalog: SemanticCatalog,
  audience: SemanticAudience,
  question: string,
  context?: BotContext,
  hint: BotIntentHint = "ask",
  limit = 8,
  availableBrainTools?: ReadonlySet<string>,
  surface: BotRunSurface = "rail",
  /**
   * 这一轮属于哪个 L1 行动的工具闭集(`ActionFlowDescriptor.tools`)。
   * 给了就再收窄一次 —— 见 `BotRunCreateRequest.flow_id`(action-plane §7.1)。
   */
  flowTools?: ReadonlySet<string>,
): readonly ToolDescriptor[] {
  const semantic = searchSemanticCatalog(catalog, question, context, 6);
  const recalled = new Set(
    semantic.cards
      .filter((card) => card.kind === "action")
      .map((card) => card.id.slice("action.".length)),
  );
  const surfaceCard = surfaceId(context);
  const preferred = HINT_TOOLS[hint];
  const ranked = BOT_TOOLS.filter((tool) => tool.audiences.includes(audience))
    // ★ 浮窗零写权限(action-plane §6)—— **构造式**收窄,不是靠模型自觉、也不是靠前端不显示按钮。
    //   浮窗随时随地都在;给它写权 = 把写权铺满全屏幕。所有写(含记录杂思)都在行动面。
    //   放在评分**之前**:被剔掉的工具连进排序都不进,不存在"分数够高就漏出来"这条路。
    .filter((tool) => surface === "act" || tool.effect !== "write")
    // ★ 按 L1 行动再收一次(action-plane §7.1)。同样放在评分之前,同样是构造式:
    //   「记录杂思」的 manifest 里根本不该出现 `board.*`,而不是"出现了但模型不该调"。
    .filter((tool) => !flowTools || flowTools.has(tool.id))
    .filter((tool) => {
      if (!availableBrainTools || tool.executor.kind === "web") return true;
      if (tool.executor.kind === "brain-mcp")
        return availableBrainTools.has(tool.executor.tool);
      return tool.executor.tools.every((name) => availableBrainTools.has(name));
    })
    .map((tool) => ({
      tool,
      score:
        (recalled.has(tool.id) ? 100 : 0) +
        (tool.surfaces.includes(surfaceCard) ? 40 : 0) +
        (tool.surfaces.includes("surface.system.cockpit") ? 20 : 0) +
        (preferred.includes(tool.id) ? 10 : 0),
    }))
    .filter((item) => item.score > 0)
    .sort(
      (left, right) =>
        right.score - left.score || left.tool.id.localeCompare(right.tool.id),
    );

  const selected: ToolDescriptor[] = [];
  const add = (tool: ToolDescriptor | undefined): void => {
    if (
      tool &&
      !selected.some((item) => item.id === tool.id) &&
      selected.length < limit
    )
      selected.push(tool);
  };
  for (const id of preferred)
    add(ranked.find((item) => item.tool.id === id)?.tool);
  for (const item of ranked) add(item.tool);
  return selected;
}
