import { DomainHeading } from "./DomainBits";
import { InfraView } from "./infra/InfraView";
import type { ResourceObjectRef } from "../resource-object";
import type { InfraGroup } from "../types";

/**
 * 基建域(ADR-0065 的问句:**我能调动什么?**)。
 * 骨架在这儿,内容全在 `infra/InfraView` —— 一张表 + 两个正交维度(桶 / 层)。
 *
 * ★ 定时任务**已从本频道移出**,升为一级频道「定时」(`?v=cron`)。
 * 判据是两个问句不同:基建回答「我**有没有** cron 这项能力」(能力存量),
 * 而那一面回答「今天这几个 job 跑成了什么样」(每天要扫的产能事实)。
 * 前者一个季度看一次,后者每天看 —— 混在一页里,高频的那个会被低频的淹掉。
 */
export function InfraDomain({
  groups,
  findings,
  onOpenObject,
}: {
  groups: InfraGroup[];
  /** 声明层的结构性问题(`snapshot.infraFindings`)。与运行时的红分开投。 */
  findings?: string[];
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  return (
    <section className="grid gap-3.5">
      <DomainHeading title="基础设施" />
      <InfraView groups={groups} findings={findings} onOpenObject={onOpenObject} />
    </section>
  );
}
