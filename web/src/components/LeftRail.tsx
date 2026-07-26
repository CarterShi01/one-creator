import { ExceptionBadge } from "./ExceptionBadge";
import { DOMAINS, GUIDES, type DomainKey, type NavKey } from "../nav";
import type { DomainAttention } from "../attention";

/**
 * 左栏 —— 品牌位 + 一列导航项,分组之间只用一条发丝线,**不写分组标题**。
 *
 * 原来每项右边挂一句解说("现在看什么"/"怎么上手")、分组上方还压一个"真相域"标题。
 * 那是**把设计文档的措辞直接搬进产品**:文档要解释为什么这么分,产品不需要——
 * 导航项是名词,点一下就知道里面是什么;每天看八遍的东西不该每天解释八遍。
 * 专业控制台(Linear / Vercel / Grafana)的侧栏一律只有名词与图标,没有一句副文案。
 *
 * 徽标语义不变:只在有异常时挂,接入页永不挂。
 */
export function LeftRail({
  active,
  onSelect,
  attention,
}: {
  active: NavKey;
  onSelect: (key: NavKey) => void;
  attention: Record<DomainKey, DomainAttention | null>;
}) {
  return (
    <nav className="oc-rail" aria-label="主导航">
      <div className="oc-brand">
        <span className="oc-brand-mark" aria-hidden />
        <span className="oc-brand-name">Cockpit</span>
      </div>

      <div className="oc-rail-stack">
        <RailItem label="消息" active={active === "home"} onSelect={() => onSelect("home")} />
      </div>

      <hr className="oc-rail-sep" />

      <div className="oc-rail-stack">
        {DOMAINS.map((d) => (
          <RailItem
            key={d.key}
            label={d.label}
            active={active === d.key}
            onSelect={() => onSelect(d.key)}
            attention={attention[d.key]}
          />
        ))}
      </div>

      <hr className="oc-rail-sep" />

      <div className="oc-rail-stack">
        {GUIDES.map((g) => (
          <RailItem key={g.key} label={g.label} active={active === g.key} onSelect={() => onSelect(g.key)} />
        ))}
      </div>
    </nav>
  );
}

function RailItem({
  label,
  active,
  onSelect,
  attention,
}: {
  label: string;
  active: boolean;
  onSelect: () => void;
  attention?: DomainAttention | null;
}) {
  return (
    <button type="button" onClick={onSelect} aria-current={active ? "page" : undefined} className="oc-rail-item">
      <span className="flex-1 truncate">{label}</span>
      {attention && (
        <ExceptionBadge
          severity={attention.severity}
          count={attention.count}
          label={`${attention.count} 条${label}关注项`}
        />
      )}
    </button>
  );
}
