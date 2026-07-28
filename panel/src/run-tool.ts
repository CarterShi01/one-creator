import type { CommandEnvelope, RunPlanProposal } from "../../contract/interaction.js";
import type { RunReceipt } from "../../contract/receipt.js";

export function runToolCall(plan: RunPlanProposal): { tool: "team_commit"; args: Record<string, unknown> } {
  const criteria = plan.success.map((item) => `- ${item}`).join("\n");
  const constraints = plan.constraints.length
    ? `\n\n约束:\n${plan.constraints.map((item) => `- ${item}`).join("\n")}`
    : "";
  return {
    tool: "team_commit",
    args: {
      project: plan.project,
      goal: plan.title,
      root_assignee: plan.assignee,
      subtasks: [{
        title: plan.title,
        assignee: plan.assignee,
        body: `${plan.body}\n\n成功判据:\n${criteria}${constraints}`,
      }],
    },
  };
}

export function runReceiptFromResult(
  command: CommandEnvelope,
  plan: RunPlanProposal,
  out: unknown,
  stagedAt = new Date().toISOString(),
): { ok: true; receipt: RunReceipt } | { ok: false; reason: string } {
  if (out == null || typeof out !== "object" || Array.isArray(out)) {
    return { ok: false, reason: "team_commit 返回形状不可识别" };
  }
  const result = out as Record<string, unknown>;
  if (result.error) return { ok: false, reason: String(result.error) };
  const staged = Array.isArray(result.staged) ? result.staged : [];
  const cardIds = staged
    .map((item) => Number((item as Record<string, unknown>)?.id))
    .filter((id) => Number.isInteger(id) && id > 0);
  if (!cardIds.length) return { ok: false, reason: "team_commit 没返回真实 staged card" };

  return {
    ok: true,
    receipt: {
      type: "run_receipt",
      command,
      state: "staged",
      project: plan.project,
      card_ids: cardIds,
      plan,
      staged_at: stagedAt,
      result,
      evidence: cardIds.map((id) => ({
        label: `kanban://${plan.project}/${id}`,
        href: `kanban://${plan.project}/${id}`,
      })),
    },
  };
}
