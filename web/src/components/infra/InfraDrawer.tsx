import { X } from "lucide-react";
import { BUCKET_HINT, HEALTH_TONE, LAYER_LABEL, LAYER_HINT, rowSeverity, type InfraRow } from "./model";
import { useFocusTrap } from "../../useFocusTrap";

/**
 * 能力原子详情 —— 与团队门户同构的抽屉。
 *
 * 表格只放**该扫的**(名字/状态/桶/层/承重),说明书(声明在哪、怎么恢复)放这里。
 * 原来这两组字段全塞在卡片里,于是一张卡 8 行、一屏放不下四张,
 * 34 条原子铺开就是一堵墙 —— 而墙的作用只有一个:让人不看它。
 */
export function InfraDrawer({ row, onClose }: { row: InfraRow | null; onClose: () => void }) {
  const trapRef = useFocusTrap<HTMLElement>(row != null, onClose);

  if (!row) return null;

  const tone = HEALTH_TONE[row.health];
  const severity = rowSeverity(row);

  return (
    <aside className="oc-drawer" aria-label="能力原子详情" ref={trapRef} tabIndex={-1}>
      <header className="oc-drawer-head">
        <div className="min-w-0">
          <span className="oc-eyebrow">{row.bucket}</span>
          <strong className="mono block truncate text-[15px]" style={{ color: "var(--ink)" }}>
            {row.name}
          </strong>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="oc-icon-btn grid flex-none place-items-center"
          aria-label="关闭详情"
          title="关闭 · Esc"
        >
          <X size={13} aria-hidden />
        </button>
      </header>

      <div className="oc-drawer-body">
        <section className="grid gap-1.5">
          <span className="oc-eyebrow">状态</span>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="oc-tag" style={{ borderColor: tone.color, color: tone.color }}>
              {tone.label}
            </span>
            <span
              className="oc-tag"
              style={{
                borderColor: row.presence ? "var(--line2)" : "var(--warn)",
                color: row.presence ? "var(--muted)" : "var(--warn)",
              }}
            >
              {row.presence ? "在手上" : "未落实"}
            </span>
            {row.critical && (
              <span className="oc-tag" style={{ borderColor: "var(--accent-dim)", color: "var(--accent)" }}>
                承重
              </span>
            )}
            {row.freshness && (
              <span className="oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
                {row.freshness}
              </span>
            )}
          </div>
          {severity && (
            <p className="m-0 text-xs" style={{ color: severity === "critical" ? "var(--crit)" : "var(--warn)" }}>
              {row.health === "red" ? "体检为红,需要处理" : "声明为承重,但当前不在手上"}
            </p>
          )}
        </section>

        <section className="grid gap-1.5">
          <span className="oc-eyebrow">坐标</span>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }} title={BUCKET_HINT[row.bucket]}>
              桶 · {row.bucket}
            </span>
            {row.domain && (
              <span className="oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
                域 · {row.domain}
              </span>
            )}
            <span
              className="oc-tag"
              style={{ borderColor: "var(--line2)", color: "var(--muted)" }}
              title={LAYER_HINT[row.layer]}
            >
              {LAYER_LABEL[row.layer] ?? row.layer}
            </span>
          </div>
          <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
            桶答"我能调动什么",层答"它长在系统哪一层" —— 两个维度正交,同一条原子两边都在。
          </p>
        </section>

        <section className="grid gap-1.5">
          <span className="oc-eyebrow">声明于</span>
          <p className="mono m-0 break-all text-xs" style={{ color: row.declared_in ? "var(--ink-dim)" : "var(--muted)" }}>
            {row.declared_in ?? "infra/system.yaml"}
          </p>
        </section>

        <section className="grid gap-1.5">
          <span className="oc-eyebrow">怎么恢复</span>
          <p className="m-0" style={{ color: row.recover_how ? "var(--ink-dim)" : "var(--muted)" }}>
            {row.recover_how ?? "未声明恢复路径 —— 承重项若缺这一条,等于没有备份计划"}
          </p>
        </section>
      </div>
    </aside>
  );
}
