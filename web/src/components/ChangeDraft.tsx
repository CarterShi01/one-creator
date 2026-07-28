import { useState } from "react";
import type { ChangeDraftResult } from "../../../contract/interaction";
import type { ChangeReceipt } from "../../../contract/receipt";

function beforeLabel(state: ChangeDraftResult["preview"]["fields"][number]["before"]): string {
  if (state.state === "missing") return "将新建";
  if (state.state === "unset") return "未声明";
  if (state.state === "unknown") return "旧值未知";
  return typeof state.value === "string" ? state.value : JSON.stringify(state.value);
}

function valueLabel(value: unknown): string {
  return typeof value === "string" ? value : JSON.stringify(value);
}

export function ChangeDraft({
  draft,
  onConfirm,
}: {
  draft: ChangeDraftResult;
  onConfirm: (draft: ChangeDraftResult) => Promise<ChangeReceipt>;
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
    <section className="oc-change-draft" aria-label="变更草案">
      <div className="flex items-center justify-between gap-2">
        <strong>系统理解</strong>
        <span className="oc-tag">{draft.preview.mode === "create" ? "新建" : draft.preview.mode === "update" ? "修改" : "旧值未知"}</span>
      </div>
      <p className="mono m-0 text-[11px]" style={{ color: "var(--muted)" }}>
        {draft.preview.target} / {draft.preview.slug}
      </p>
      <dl className="oc-change-fields">
        {draft.preview.fields.map((field) => (
          <div key={field.field}>
            <dt>{field.field}</dt>
            <dd>
              <span>{beforeLabel(field.before)}</span>
              <span aria-hidden>→</span>
              <strong>{valueLabel(field.after)}</strong>
            </dd>
          </div>
        ))}
      </dl>
      {draft.preview.warning && <p className="m-0 text-[11px]" style={{ color: "var(--warn)" }}>{draft.preview.warning}</p>}
      {state.kind === "error" && <p className="m-0 text-[11px]" style={{ color: "var(--warn)" }}>{state.message}</p>}
      <button
        type="button"
        onClick={() => void confirm()}
        disabled={state.kind === "sending"}
        className="action-primary min-h-[31px] rounded-lg border px-[11px] text-xs disabled:opacity-40"
      >
        {state.kind === "sending" ? "正在应用…" : "确认应用"}
      </button>
    </section>
  );
}
