import { CircleCheck, CircleHelp, TriangleAlert } from "lucide-react";
import type { SystemPage } from "../../../contract/experience";
import { cockpitRouteForRef } from "../refs";
import { RouteLink } from "./RouteLink";

const LABELS: Record<string, string> = {
  object_database: "对象数据库", runtime_databases: "运行数据库", activation: "存储激活",
  git_backup: "Git 备份", desk_snapshot: "文件快照", provider_snapshot: "Provider 快照",
  recovery_restore_drill: "恢复演练", derived_index: "派生索引", notebook_federation: "笔记联合索引",
};

export function StorageHealthDomain({ page }: { page: SystemPage }) {
  const health = page.storage;
  if (!health?.available) return (
    <section className="grid gap-2" aria-labelledby="storage-health-title">
      <h2 id="storage-health-title" className="m-0 text-sm font-semibold">存储健康</h2>
      <p className="oc-empty">健康收据尚未生成或不可读。请由自动任务或管理员显式刷新；页面不会在请求时运行体检。</p>
    </section>
  );
  return (
    <section className="grid gap-3" aria-labelledby="storage-health-title">
      <header className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <span className="oc-eyebrow">管理员 · 运维</span>
          <h2 id="storage-health-title" className="m-0 mt-1 text-sm font-semibold">存储健康</h2>
        </div>
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
          收据生成于 {health.generated_at ?? "未知"} · {health.summary.healthy}/{health.summary.total} 健康
        </p>
      </header>
      {health.stale && <p className="m-0 text-xs" style={{ color: "var(--warn)" }}>收据已过期；以下不是实时状态。</p>}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {Object.entries(health.items).map(([name, item]) => {
          const status = !item.available ? "信号不可用" : item.ok ? "正常" : "需要处理";
          const statusColor = !item.available ? "var(--muted)" : item.ok ? "var(--ok)" : "var(--danger)";
          const target = item.target_ref ? cockpitRouteForRef(item.target_ref) : null;
          return (
            <article className="grid min-w-0 gap-3 rounded-[10px] border p-3" style={{ borderColor: "var(--line)", background: "var(--panel2)" }} key={name}>
              <div className="flex min-w-0 items-center justify-between gap-3">
                <h3 className="m-0 flex min-w-0 items-center gap-2 text-xs font-semibold">
                  {item.available
                    ? item.ok ? <CircleCheck size={15} color="var(--ok)" aria-hidden /> : <TriangleAlert size={15} color="var(--danger)" aria-hidden />
                    : <CircleHelp size={15} aria-hidden />}
                  <span className="truncate">{LABELS[name] ?? name}</span>
                </h3>
                <span className="whitespace-nowrap text-[11px]" style={{ color: statusColor }}>{status}</span>
              </div>
              {Object.keys(item.metrics).length > 0 ? (
                <dl className="m-0 grid gap-1.5 text-[11px]">
                  {Object.entries(item.metrics).map(([key, value]) => (
                    <div className="grid grid-cols-[minmax(80px,0.8fr)_minmax(0,1.2fr)] gap-3" key={key}>
                      <dt className="min-w-0 break-words" style={{ color: "var(--muted)" }}>{key}</dt>
                      <dd className="m-0 min-w-0 break-words text-right mono" style={{ color: "var(--ink-dim)" }}>{String(value)}</dd>
                    </div>
                  ))}
                </dl>
              ) : <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>没有附加指标</p>}
              {target && <RouteLink route={target} className="text-[11px]" title="查看这项存储检查对应的使用面">
                查看对应模块 →
              </RouteLink>}
            </article>
          );
        })}
      </div>
    </section>
  );
}
