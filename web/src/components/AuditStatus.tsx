import { useEffect, useState } from "react";
import { Check, RefreshCw, TriangleAlert } from "lucide-react";
import type { AuditStatus } from "../../../contract/receipt";
import { retryRecord } from "../api";
import { RefLink } from "./RefLink";

export function AuditStatusView({
  audit,
  onChange,
}: {
  audit?: AuditStatus;
  onChange?: (audit: AuditStatus) => void;
}) {
  const [current, setCurrent] = useState(audit);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setCurrent(audit);
    setError(null);
  }, [audit]);

  if (!current) return null;
  if (current.state === "recorded") {
    return (
      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px]" style={{ color: "var(--ok)" }}>
        <Check size={13} aria-hidden />
        <span>已入权威记录</span>
        <RefLink refItem={current.ref} />
      </div>
    );
  }

  async function retry() {
    if (!current || current.state !== "pending" || busy) return;
    setBusy(true);
    setError(null);
    try {
      const next = await retryRecord(current);
      setCurrent(next);
      onChange?.(next);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px]" role="status" style={{ color: "var(--warn)" }}>
      <TriangleAlert size={13} aria-hidden />
      <span title={current.detail}>动作已成功，审计待重试</span>
      <button type="button" className="oc-btn" disabled={busy} onClick={() => void retry()}>
        <RefreshCw size={12} aria-hidden />
        {busy ? "重试中" : "重试审计"}
      </button>
      {error && <span>{error}</span>}
    </div>
  );
}