import { useState } from "react";
import type { RunDraftResult } from "../../../contract/interaction";
import type { RunReceipt } from "../../../contract/receipt";

export function RunDraft({ draft, onConfirm }: {
  draft: RunDraftResult;
  onConfirm: (draft: RunDraftResult) => Promise<RunReceipt>;
}) {
  const [state, setState] = useState<{ kind: "idle" } | { kind: "sending" } | { kind: "error"; message: string }>({ kind: "idle" });
  async function confirm() {
    setState({ kind: "sending" });
    try {
      await onConfirm(draft);
    } catch (error) {
      setState({ kind: "error", message: error instanceof Error ? error.message : String(error) });
    }
  }
  return (
    <section className="oc-change-draft" aria-label="Hermes 执行卡草案">
      <div className="flex items-center justify-between gap-2">
        <strong>执行卡草案</strong>
        <span className="oc-tag">Hermes</span>
      </div>
      <dl className="oc-change-fields">
        <div><dt>项目</dt><dd><strong>{draft.plan.project}</strong></dd></div>
        <div><dt>交付物</dt><dd><strong>{draft.plan.title}</strong></dd></div>
        <div><dt>执行者</dt><dd><strong>@{draft.plan.assignee}</strong></dd></div>
        <div><dt>成功判据</dt><dd><strong>{draft.plan.success.join(" · ")}</strong></dd></div>
        {draft.plan.constraints.length > 0 && <div><dt>约束</dt><dd><strong>{draft.plan.constraints.join(" · ")}</strong></dd></div>}
      </dl>
      <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
        确认只会调用既有 team_commit 创建一张卡;后续状态由 Hermes 看板拥有。
      </p>
      {state.kind === "error" && <p className="m-0 text-[11px]" style={{ color: "var(--warn)" }}>{state.message}</p>}
      <button type="button" onClick={() => void confirm()} disabled={state.kind === "sending"}
        className="action-primary min-h-[31px] rounded-lg border px-[11px] text-xs disabled:opacity-40">
        {state.kind === "sending" ? "正在落卡…" : "确认落卡"}
      </button>
    </section>
  );
}
