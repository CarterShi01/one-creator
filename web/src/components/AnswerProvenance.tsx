import type { AskResult } from "../api";

export function AnswerProvenance({ result }: { result: AskResult }) {
  const source = result.consulted
    ? `${result.consulted.profile} · ${result.consulted.task}${result.consulted.elapsed_ms != null ? ` · ${(result.consulted.elapsed_ms / 1000).toFixed(1)}s` : ""}`
    : [
        result.semantic_refs?.length ? "系统说明书" : null,
        result.dynamic_context?.length ? "动态正文" : null,
        "实时快照",
      ].filter(Boolean).join(" + ");
  const usage = result.llm_usage ? ` · ${result.llm_usage.total_tokens} tokens` : "";

  return (
    <p className="m-0 text-[11px]" style={{ color: result.triage_fallback ? "var(--warn)" : "var(--muted)" }}>
      {source}{usage}
      {result.consulted?.truncated && " · 原话已截断"}
      {result.triage_fallback && " · 已降级"}
      {result.semantic_fallback && " · 说明书不可用"}
      {result.context_fallback && " · 正文不可用"}
    </p>
  );
}
