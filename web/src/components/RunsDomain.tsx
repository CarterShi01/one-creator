import { Activity } from "lucide-react";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";

export function RunsDomain() {
  return (
    <section className="grid gap-3.5">
      <DomainHeading title="运行" />
      <EmptyState
        icon={Activity}
        title="运行投影尚未接入"
        hint="这里不会另建看板。后续只读取 Hermes card / run / event,回答当前节点、持球者与真实依赖。"
      />
    </section>
  );
}
