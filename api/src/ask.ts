import { config } from "./config.js";
import type { CockpitSnapshot, Ref } from "../../contract/cockpit.js";

/**
 * Bot —— **只吃 bus 快照 + 公网就近调用的 LLM**(PLAN §5 / ADR 0063)。
 *
 * 三条硬约束,逐条落在代码里:
 * 1. **不回连私域**:上下文只来自已经躺在公网的这份快照,没有任何私域调用路径。
 * 2. **不复用 Hermes persona**:这里没有人格皮,只有一个"读快照答问题"的系统提示。
 * 3. **不越过 metadata-only**:快照本身就没有正文,所以 bot 也无从泄漏正文 ——
 *    安全性是**结构给的**,不是靠提示词里写"不要泄漏"。
 *
 * 后端默认走腾讯 LKEAP 的 OpenAI 兼容端点(与 one-creator `external/router/cli-proxy-api`
 * 的 `tencent-lkeap` 同一个 provider),换任何 OpenAI 兼容后端只改环境变量 —— 不锁死。
 */

const SYSTEM_PROMPT = `你是 oc-cockpit 座舱里的助手。你只能看到一份**元数据快照**(状态、时间、计数、引用),
看不到任何记忆正文、对话内容或凭据 —— 它们从未离开私域。

回答规则:
- 只依据快照作答。快照里没有的,直说"快照里没有这项",并指出该去哪里看,**不要猜测或编造**。
- 简短。创始人的带宽是恒定的,答案压到能决策为止,不复述整份快照。
- 优先给"现在需要你做什么",而不是罗列库存。
- 用中文回答。`;

export interface AskResult {
  answer: string;
  jumps: Ref[];
  sources_used: string[];
}

/**
 * 把快照压成给 LLM 的上下文 —— 这是另一种分辨率的上下文编译:
 * 给 agent 的目标是**意图保真**(核心意图最显著、恰好不失真),不是给人看的极简。
 *
 * 导出仅为让冒烟测试直接盯住它的安全不变式(不含正文 / 不含凭据 / 不含私域路径)。
 * 这条边界值得有测试兜着,不能只靠「快照本来就是干净的」这个上游假设。
 */
export function contextFor(snap: CockpitSnapshot): string {
  const lines: string[] = [];

  lines.push(`# 快照 ${snap.generated_at}(${snap.refreshed_by} 刷新)`);

  const dead = Object.entries(snap.sources).filter(([, s]) => !s.ok);
  if (dead.length) {
    lines.push(`失联源:${dead.map(([k, s]) => `${k}(${s.detail ?? "无详情"})`).join(" · ")}`);
  }

  lines.push(`\n# 焦点\n主线:${snap.focus.mainline}`);
  if (snap.focus.weekly.length) lines.push(`本周:${snap.focus.weekly.join(" · ")}`);
  if (snap.focus.notdoing.length) lines.push(`不做:${snap.focus.notdoing.join(" · ")}`);

  lines.push("\n# 现在需要你(按严重度)");
  for (const m of snap.messages) {
    lines.push(`- [${m.severity}/${m.group}] ${m.summary} | 证据:${m.evidence_ref.href}${m.guide ? ` | 指引:${m.guide}` : ""}`);
  }

  lines.push("\n# 项目");
  for (const g of snap.projects) {
    for (const p of g.projects) {
      lines.push(
        `- ${p.slug}(${p.category}/${p.substrate})${p.attention ? ` 需关注:${p.attention.note}` : ""}` +
          ` running=${p.running} blocked=${p.blocked} ready=${p.ready}`,
      );
    }
  }

  lines.push(`\n# 团队\n角色 ${snap.team.roles} 个:${snap.team.divisions.map((d) => `${d.label}=${d.count}`).join(" · ")}`);

  lines.push("\n# 基础设施(能力注册表)");
  for (const g of snap.infra) {
    const reds = g.items.filter((i) => i.health === "red");
    lines.push(
      `- ${g.category}:共 ${g.items.length} 项` +
        (reds.length ? `,红:${reds.map((i) => `${i.name}(${i.recover_how ?? "无恢复说明"})`).join(" · ")}` : ",全部正常"),
    );
  }

  if (snap.intents.length) {
    lines.push(`\n# 意图\n${snap.intents.map((i) => `- ${i.id} ${i.target} ${i.state}`).join("\n")}`);
  }

  return lines.join("\n");
}

/** 从答案里挑出快照中真实存在的引用当跳转 —— 不让模型自由发明 URL。 */
export function jumpsFor(snap: CockpitSnapshot, answer: string): Ref[] {
  const candidates: Ref[] = [
    ...snap.messages.map((m) => m.evidence_ref),
    ...snap.messages.flatMap((m) => (m.action_ref ? [m.action_ref] : [])),
    ...snap.projects.flatMap((g) => g.projects.flatMap((p) => (p.memory_ref ? [p.memory_ref] : []))),
  ];

  const seen = new Set<string>();
  return candidates
    .filter((r) => answer.includes(r.label) || answer.includes(r.href))
    .filter((r) => (seen.has(r.href) ? false : (seen.add(r.href), true)))
    .slice(0, 6);
}

export async function ask(snap: CockpitSnapshot, question: string): Promise<AskResult> {
  if (!config.llm.apiKey) {
    throw new Error("未配置 OC_LLM_API_KEY,bot 不可用");
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), config.llm.timeoutMs);

  try {
    const res = await fetch(`${config.llm.baseUrl}/chat/completions`, {
      method: "POST",
      headers: {
        "content-type": "application/json",
        authorization: `Bearer ${config.llm.apiKey}`,
      },
      body: JSON.stringify({
        model: config.llm.model,
        messages: [
          { role: "system", content: SYSTEM_PROMPT },
          { role: "user", content: `${contextFor(snap)}\n\n---\n问题:${question}` },
        ],
        temperature: 0.2,
        // 答案上限既是成本闸也是设计约束:§3.4 要「压到能决策为止」,长答案反过来淹带宽。
        max_tokens: config.llm.maxAnswerTokens,
        stream: false,
      }),
      signal: controller.signal,
    });

    if (!res.ok) {
      throw new Error(`LLM ${res.status}: ${(await res.text()).slice(0, 200)}`);
    }

    const data = (await res.json()) as { choices?: { message?: { content?: string } }[] };
    const answer = data.choices?.[0]?.message?.content?.trim() ?? "";
    if (!answer) throw new Error("LLM 返回空答案");

    return {
      answer,
      jumps: jumpsFor(snap, answer),
      sources_used: Object.keys(snap.sources).filter((k) => snap.sources[k].ok),
    };
  } finally {
    clearTimeout(timer);
  }
}
