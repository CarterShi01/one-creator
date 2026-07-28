import { DomainHeading } from "./DomainBits";
import { InfraView } from "./infra/InfraView";
import type { ResourceObjectRef } from "../resource-object";
import type { InfraGroup } from "../types";

/**
 * 基建域(ADR-0065 的问句:**我能调动什么?**)。
 * 骨架在这儿,内容全在 `infra/InfraView` —— 一张表 + 两个正交维度(桶 / 层)。
 */
export function InfraDomain({
  groups,
  onOpenObject,
}: {
  groups: InfraGroup[];
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  return (
    <section className="grid gap-3.5">
      <DomainHeading title="基础设施" />
      <InfraView groups={groups} onOpenObject={onOpenObject} />
    </section>
  );
}
