import type { MessageItem } from "./types";

/**
 * 命令化"指路" —— 把一条消息压成**能直接粘给手的一段简报**。
 *
 * ## 为什么这是产品的核心而不是一个小功能
 * 座舱在公网只读、执行全在私域,所以它对每条异常能做的最大贡献就是"指路"。
 * 原来指路是一行灰字("控制面 · 放行 / 驳回")+ 一个复制标识符的按钮 ——
 * 人拿到 `kanban://one-creator/305` 之后,还得自己回忆卡在哪、要说什么、给哪只手。
 * 那段回忆才是真正的成本,而它每天重复发生。
 *
 * 这里把那段回忆**预先编译好**:一段自带证据引用、归属项目、可执行工具名与原始指引的文本,
 * 粘进 Claude Code / 终端 / 另一台机的对话框就能开工。这正是 CLAUDE.md 说的
 * "给定接收者(agent)+ 任务,编译出恰好保真的上下文" —— 接收者是手,所以格式是给手读的。
 *
 * ## 自限
 * · **不编造命令**。工具名只来自 `action_ref` / `actions`,没有就不写那一行 ——
 *   一条跑不通的命令比没有命令更贵。
 * · 不含任何凭据、不含记忆正文(快照里本来就没有)。
 * · 输出是**给人过目的简报**,不是自动执行的脚本;第一行就写明来源与时间。
 */
export function toHandBrief(item: MessageItem, generatedAt: string): string {
  const lines: string[] = [];

  lines.push(`# 来自 oc-cockpit(快照 ${generatedAt})`);
  lines.push(`# 严重度:${item.severity}${item.origin ? ` · 归属:${item.origin.label}` : ""}`);
  lines.push("");
  lines.push(item.summary);
  lines.push("");
  lines.push(`证据:${item.evidence_ref.label} <${item.evidence_ref.href}>`);
  if (item.action_ref) {
    lines.push(`操作面:${item.action_ref.label} <${item.action_ref.href}>`);
  }
  if (item.actions && item.actions.length > 0) {
    // 只列服务端给的动作名,不拼参数 —— 拼错的参数会让手跑出一个看似成功的错误结果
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
