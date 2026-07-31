import { DomainHeading } from "./DomainBits";
import { InfraView } from "./infra/InfraView";
import { CronPanel } from "./CronPanel";
import type { ResourceObjectRef } from "../resource-object";
import type { CronJobProjection, InfraGroup } from "../types";

/**
 * 基建域(ADR-0065 的问句:**我能调动什么?**)。
 * 骨架在这儿,内容全在 `infra/InfraView` —— 一张表 + 两个正交维度(桶 / 层)。
 *
 * 定时任务接在同一频道而不新开 tab:cron 是**产能存量**的一部分
 * (系统自动在跑的东西)，与 Machine/Hand/Component 同域 —— 它回答的仍是
 * 「我能调动什么」，只不过那些东西不用我叫就会自己动。
 * webui 把它做成独立 tab 是**工具视角**;Cockpit 按生命周期组织。
 */
export function InfraDomain({
  groups,
  cron,
  onOpenObject,
}: {
  groups: InfraGroup[];
  /** `null` = 源不可达(渲染故障态);`[]` = 权威确认没有 job。两者不混。 */
  cron?: CronJobProjection[] | null;
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  return (
    <section className="grid gap-3.5">
      <DomainHeading title="基础设施" />
      <InfraView groups={groups} onOpenObject={onOpenObject} />
      {cron !== undefined && (
        <section className="grid gap-2" aria-label="定时任务">
          <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>
            定时任务
          </h3>
          <CronPanel jobs={cron} />
        </section>
      )}
    </section>
  );
}
