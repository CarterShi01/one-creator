import type { BotAnswer } from "../../../contract/bot-run";

export function AnswerProvenance({ result }: { result: BotAnswer }) {
  const source = [result.semantic_refs.length ? "系统说明书" : null, "实时快照", result.tool_refs.length ? "Function Evidence" : null]
    .filter(Boolean).join(" + ");
  const usage = ` · ${result.llm_usage.total_tokens} tokens`;

  return (
    <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
      {source}{usage}
    </p>
  );
}
