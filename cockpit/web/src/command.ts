import type { MessageItem } from "./types";

/**
 * Command-shaped guidance, compressing a message into a briefing that can
 * be pasted directly to a hand.
 *
 * Why this is core to the product rather than a small feature: the cockpit
 * is read-only on the public side, with execution entirely on the private
 * side, so the biggest contribution it can make on any exception is
 * pointing the way. Guidance used to be a gray line of text plus a button
 * copying a bare identifier — a person then had to remember on their own
 * which card that was, what to say, and which hand to send it to. That
 * recall is the real cost, repeated every day.
 *
 * This pre-compiles that recall: a block of text carrying its own evidence
 * reference, owning project, an executable tool name, and the original
 * guidance, ready to paste directly into a conversation and get to work.
 * This is a literal implementation of compiling context that's exactly
 * faithful for a given recipient and task — the recipient here is a hand,
 * so the format is written for a hand to read.
 *
 * Self-imposed limits: never fabricates a command — a tool name is used
 * only when it comes from the message's own action reference, and the line
 * is simply omitted otherwise, since a command that doesn't work is worse
 * than no command at all; carries no credentials and no memory bodies
 * (the snapshot never has any to begin with); and the output is a briefing
 * for a person to review, not a script that auto-executes — the first line
 * always states its source and time.
 */
export function toHandBrief(item: MessageItem, generatedAt: string): string {
  const lines: string[] = [];

  lines.push(`# 来自 oc-cockpit(查询时间 ${generatedAt})`);
  lines.push(`# 严重度:${item.severity}${item.origin ? ` · 归属:${item.origin.label}` : ""}`);
  lines.push("");
  lines.push(item.summary);
  lines.push("");
  lines.push(`证据:${item.evidence_ref.label} <${item.evidence_ref.href}>`);
  if (item.action_ref) {
    lines.push(`操作面:${item.action_ref.label} <${item.action_ref.href}>`);
  }
  if (item.actions && item.actions.length > 0) {
    // lists only the action name the server provided, never assembles
    // parameters — a wrong assembled parameter could make a hand produce a
    // result that looks successful but is wrong
    lines.push(`可用动作:${item.actions.map((a) => a.label).join(" / ")}`);
  }
  if (item.guide) {
    lines.push("");
    lines.push(`要求:${item.guide}`);
  }
  lines.push("");
  lines.push("请在私域控制面完成上述处理,完成后把结论回写到对应真相源。");

  return lines.join("\n");
}
