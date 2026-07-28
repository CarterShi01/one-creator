import { Check } from "lucide-react";
import type { RunReceipt as RunReceiptData } from "../../../contract/receipt";
import { RefLink } from "./RefLink";
import { AuditStatusView } from "./AuditStatus";
import type { AuditStatus } from "../../../contract/receipt";

export function RunReceipt({
  receipt,
  onAuditChange,
}: {
  receipt: RunReceiptData;
  onAuditChange?: (audit: AuditStatus) => void;
}) {
  return (
    <section className="oc-change-receipt" aria-label="任务回执">
      <div className="flex items-center gap-2" style={{ color: "var(--ok)" }}>
        <Check size={14} aria-hidden />
        <strong>已落到 Hermes 看板</strong>
      </div>
      <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
        {receipt.project} · 卡 {receipt.card_ids.join(" / ")} · 等待 dispatcher 推进
      </p>
      {receipt.evidence.map((item) => <RefLink key={item.href} refItem={item} />)}
      <AuditStatusView audit={receipt.audit} onChange={onAuditChange} />
    </section>
  );
}
