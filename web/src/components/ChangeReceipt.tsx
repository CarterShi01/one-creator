import { Check } from "lucide-react";
import type { ChangeReceipt as ChangeReceiptData } from "../../../contract/receipt";
import { RefLink } from "./RefLink";
import { AuditStatusView } from "./AuditStatus";
import type { AuditStatus } from "../../../contract/receipt";

export function ChangeReceipt({
  receipt,
  onAuditChange,
}: {
  receipt: ChangeReceiptData;
  onAuditChange?: (audit: AuditStatus) => void;
}) {
  return (
    <section className="oc-change-receipt" aria-label="变更回执">
      <div className="flex items-center gap-2" style={{ color: "var(--ok)" }}>
        <Check size={14} aria-hidden />
        <strong>已由私域应用</strong>
      </div>
      <p className="mono m-0 text-[11px]" style={{ color: "var(--muted)" }}>
        {receipt.target} / {receipt.slug} · {receipt.intent_id}
      </p>
      {receipt.evidence.map((evidence) => (
        <RefLink key={evidence.href} refItem={evidence} />
      ))}
      <AuditStatusView audit={receipt.audit} onChange={onAuditChange} />
    </section>
  );
}
