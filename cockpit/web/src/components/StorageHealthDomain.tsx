import { CircleCheck, CircleHelp, TriangleAlert } from "lucide-react";
import type { CockpitSnapshot } from "../types";

const LABELS: Record<string, string> = {
  object_database: "Object DB", runtime_databases: "Runtime DB", activation: "Storage activation",
  git_backup: "Git backup", desk_snapshot: "Desk snapshot", provider_snapshot: "Provider snapshot",
  recovery_restore_drill: "恢复演练", derived_index: "Derived index", notebook_federation: "Notebook federation",
};

export function StorageHealthDomain({ snapshot }: { snapshot: CockpitSnapshot }) {
  const health = snapshot.storage;
  if (!health?.available) return <section className="oc-page"><h1>Storage Health</h1><p className="oc-empty">健康收据尚未生成或不可读。请由 cron/管理员显式刷新；页面不会同步运行 Doctor。</p></section>;
  return <section className="oc-page"><header className="oc-page-head"><div><span className="oc-eyebrow">管理员 · 运维</span><h1>Storage Health</h1></div></header>
    {health.stale && <p style={{ color: "var(--warn)" }}>收据已过期；以下不是实时状态。</p>}
    <p className="oc-muted">收据生成于 {health.generated_at ?? "未知"} · {health.summary.healthy}/{health.summary.total} 健康</p>
    <div className="oc-status-grid">{Object.entries(health.items).map(([name, item]) => <article className="oc-card" key={name}>
      <h2>{item.available ? item.ok ? <CircleCheck size={16} color="var(--ok)" /> : <TriangleAlert size={16} color="var(--danger)" /> : <CircleHelp size={16} />}{LABELS[name] ?? name}</h2>
      <p>{!item.available ? "信号不可用" : item.ok ? "正常" : "需要处理"}</p>
      <dl className="oc-kv">{Object.entries(item.metrics).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{String(value)}</dd></div>)}</dl>
    </article>)}</div>
  </section>;
}
