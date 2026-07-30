import type { BotContext } from "../../../contract/consult.js";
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
): readonly ToolDescriptor[] {
  const semantic = searchSemanticCatalog(catalog, question, context, 6);
  const recalled = new Set(
    semantic.cards
      .filter((card) => card.kind === "action")
      .map((card) => card.id.slice("action.".length)),
  );
  const surface = surfaceId(context);
  const preferred = HINT_TOOLS[hint];
  const ranked = BOT_TOOLS.filter((tool) => tool.audiences.includes(audience))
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
        (tool.surfaces.includes(surface) ? 40 : 0) +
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
