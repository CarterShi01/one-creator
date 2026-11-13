import { useId, useRef, useState } from "react";

export function InlineEdit({ value, label, onSave, disabled = false, maxLength = 200 }: {
  readonly value: string; readonly label: string; readonly onSave: (value: string) => Promise<unknown>;
  readonly disabled?: boolean; readonly maxLength?: number;
}) {
  const [editing, setEditing] = useState(false), [draft, setDraft] = useState(value);
  const [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const pending = useRef(false), cancelled = useRef(false), input = useRef<HTMLInputElement>(null);
  const id = useId();
  const save = async () => {
    if (pending.current || cancelled.current) return;
    if (!draft.trim()) { setError("内容不能为空。"); return; }
    if (draft.trim() === value) { setEditing(false); return; }
    pending.current = true; setBusy(true); setError("");
    try { await onSave(draft.trim()); setEditing(false); }
    catch { setError("保存没有完成，请检查连接后重试。"); requestAnimationFrame(() => input.current?.focus()); }
    finally { pending.current = false; setBusy(false); }
  };
  return <span className="oc-inline-edit">{editing
    ? <input ref={input} autoFocus aria-label={label} aria-describedby={id} disabled={busy} maxLength={maxLength} value={draft}
      onChange={(event) => setDraft(event.target.value)} onBlur={() => { void save(); }} onKeyDown={(event) => {
        if (event.key === "Enter") { event.preventDefault(); void save(); }
        else if (event.key === "Escape") { event.preventDefault(); cancelled.current = true; setEditing(false); setError(""); }
      }} />
    : <button type="button" className="quiet" disabled={disabled} aria-label={`编辑${label}`} onClick={() => {
      cancelled.current = false; setDraft(value); setError(""); setEditing(true);
    }}>{value}</button>}
    {editing ? <small id={id}>{busy ? "正在保存…" : "Enter 保存 · Escape 取消"}</small> : null}
    {error ? <small role="alert">{error}</small> : null}
  </span>;
}
