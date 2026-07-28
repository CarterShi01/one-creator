import { History } from "lucide-react";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";

export function RecordsDomain() {
  return (
    <section className="grid gap-3.5">
      <DomainHeading title="记录" />
      <EmptyState
        icon={History}
        title="还没有可持久读取的回执索引"
        hint="不使用浏览器历史冒充事实。声明变更回执会先在当前交互中出现,跨刷新记录等待私域 runlog / receipt 索引。"
      />
    </section>
  );
}
