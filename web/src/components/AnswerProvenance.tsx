import type { AskResult } from "../api";

export function AnswerProvenance({ result }: { result: AskResult }) {
  const text = result.consulted
    ? `${result.consulted.profile} · ${result.consulted.task}${result.consulted.elapsed_ms != null ? ` · ${(result.consulted.elapsed_ms / 1000).toFixed(1)}s` : ""}`
    : "座舱助手 · 仅快照";

  return (
    <p className="m-0 text-[11px]" style={{ color: result.triage_fallback ? "var(--warn)" : "var(--muted)" }}>
      {text}
      {result.consulted?.truncated && " · 原话已截断"}
      {result.triage_fallback && " · 已降级"}
    </p>
  );
}
