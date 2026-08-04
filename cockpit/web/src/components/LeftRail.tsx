import { Activity, Inbox, LogOut, Map, ShieldAlert, type LucideIcon } from "lucide-react";
import { ExceptionBadge } from "./ExceptionBadge";
import { DOMAINS, EDGE, FLOW, GUIDES, LORE, ACT, type DomainKey, type NavKey } from "../nav";
import type { DomainAttention } from "../attention";
import type { CockpitSnapshot } from "../types";
import type { ResourceObjectRef } from "../resource-object";
import { ResourceTree } from "./ResourceTree";

/**
 * 左栏 —— 品牌位 + 一列导航项 + 底部账户区,分组之间只用一条发丝线,**不写分组标题**。
 *
 * 原来每项右边挂一句解说("现在看什么"/"怎么上手")、分组上方还压一个"真相域"标题。
 * 那是**把设计文档的措辞直接搬进产品**:文档要解释为什么这么分,产品不需要——
 * 导航项是名词,点一下就知道里面是什么;每天看八遍的东西不该每天解释八遍。
 *
 * P1-7 补两件专业控制台一定有、这里原本没有的东西:
 *   · **图标**。原注释引 Linear / Vercel / Grafana 说"侧栏只有名词与图标",
 *     但这里只有名词、没有图标 —— 220px 宽的栏九成是空白,扫视没有任何锚点。
 *   · **底部账户区**。"我是谁登录的、这台开没开免登录、怎么退出"原本挤在顶栏右上角,
 *     跟新鲜度、失联源混成一排。身份是常驻慢变量,该有自己的固定位置。
 *
 * 徽标语义不变:只在有异常时挂,接入页永不挂。
 */
export function LeftRail({
  active,
  mapKind,
  onSelect,
  onSelectDomain,
  onSelectGroup,
  onSelectObject,
  attention,
  snapshot,
  selectedObject,
  user,
  loginBypass,
  onLogout,
  partner = false,
}: {
  active: NavKey;
  mapKind: DomainKey;
  onSelect: (key: NavKey) => void;
  onSelectDomain: (key: DomainKey) => void;
  onSelectGroup: (domain: DomainKey, group: string) => void;
  onSelectObject: (ref: ResourceObjectRef) => void;
  attention: Record<DomainKey, DomainAttention | null>;
  snapshot: CockpitSnapshot;
  selectedObject: ResourceObjectRef | null;
  user: string | null;
  loginBypass: boolean;
  onLogout: () => void;
  partner?: boolean;
}) {
  const activeDomain = active === "map"
    ? mapKind
    : DOMAINS.some((domain) => domain.key === active)
      ? active as DomainKey
      : null;
  return (
    <nav className="oc-rail" aria-label="主导航">
      <div className="oc-brand">
        <span className="oc-brand-mark" aria-hidden />
        <span className="oc-brand-name">Cockpit</span>
      </div>

      <div className="oc-rail-stack">
        {EDGE.map((item) => (
          <RailItem
            key={item.key}
            label={item.label}
            Icon={item.Icon}
            active={active === item.key}
            onSelect={() => onSelect(item.key)}
          />
        ))}
      </div>

      {/*
        第二区 —— 与第一区的分界是「要不要我现在动」:上面两格需要我(系统对我说 / 我对系统说),
        这两格是**已经在动**的东西,我只是去看一眼。靠这道视觉分隔让那条边界看得见(nav.ts::FLOW)。
      */}
      <div className="oc-rail-stack">
        {FLOW.map((item) => (
          <RailItem
            key={item.key}
            label={item.label}
            Icon={item.Icon}
            active={active === item.key || (item.key === "runs" && (active === "workitem" || active === "run"))}
            onSelect={() => onSelect(item.key)}
          />
        ))}
      </div>

      <hr className="oc-rail-sep" />

      <span className="oc-rail-section">地图</span>
      <ResourceTree
        snapshot={snapshot}
        activeDomain={activeDomain}
        selectedObject={selectedObject}
        attention={attention}
        partner={partner}
        onSelectDomain={onSelectDomain}
        onSelectGroup={onSelectGroup}
        onSelectObject={onSelectObject}
      />

      {!partner && <hr className="oc-rail-sep" />}

      {!partner && <div className="oc-rail-stack">
        {/* 笔记与接入同区:两者都**永远无异常**,故都不进真相域(见 nav.ts::LORE)。
            笔记在前 —— 它是每天可能翻的先验,接入是一次性路径。 */}
        {LORE.map((g) => (
          <RailItem
            key={g.key}
            label={g.label}
            Icon={g.Icon}
            active={active === g.key}
            onSelect={() => onSelect(g.key)}
          />
        ))}
        {GUIDES.map((g) => (
          <RailItem
            key={g.key}
            label={g.label}
            Icon={g.Icon}
            active={active === g.key}
            onSelect={() => onSelect(g.key)}
          />
        ))}
      </div>}

      {/* 账户区:推到栏底(窄屏时 .oc-rail 变横条,这块会跟着排到最右) */}
      <div className="oc-rail-foot">
        {loginBypass && (
          <span
            className="oc-rail-warn"
            title="OC_LOGIN_BYPASS=1:登录鉴权已关闭(测试环境专用)。公网部署必须拿掉。"
          >
            <ShieldAlert size={13} aria-hidden className="flex-none" />
            <span className="truncate">免登录</span>
          </span>
        )}

        {/* user 为 null = 这台没开登录(本机开发 / 只 token 守门),那就不该摆一个退不了的退出按钮 */}
        {user && (
          <div className="oc-rail-user">
            <span className="oc-rail-avatar" aria-hidden>
              {user.slice(0, 1).toUpperCase()}
            </span>
            <span className="min-w-0 flex-1 truncate" title={`已登录:${user}`}>
              {user}
            </span>
            <button
              type="button"
              onClick={onLogout}
              className="oc-icon-btn grid flex-none place-items-center"
              title="退出登录"
              aria-label="退出登录"
            >
              <LogOut size={13} aria-hidden />
            </button>
          </div>
        )}
      </div>

      <div className="oc-mobile-nav" role="navigation" aria-label="手机导航">
        <RailItem label="收件箱" Icon={Inbox} active={active === "home"} onSelect={() => onSelect("home")} />
        <RailItem label={ACT.label} Icon={ACT.Icon} active={active === ACT.key} onSelect={() => onSelect(ACT.key)} />
        <RailItem
          label="任务"
          Icon={Activity}
          active={["runs", "workitem", "run"].includes(active)}
          onSelect={() => onSelect("runs")}
        />
        <RailItem
          label="地图"
          Icon={Map}
          active={active === "map" || DOMAINS.some((domain) => domain.key === active)}
          onSelect={() => onSelectDomain(partner ? "projects" : mapKind)}
        />
      </div>
    </nav>
  );
}

function RailItem({
  label,
  Icon,
  active,
  onSelect,
  attention,
}: {
  label: string;
  Icon: LucideIcon;
  active: boolean;
  onSelect: () => void;
  attention?: DomainAttention | null;
}) {
  return (
    <button type="button" onClick={onSelect} aria-current={active ? "page" : undefined} className="oc-rail-item">
      {/* strokeWidth 1.75 而非默认 2:13px 字号旁边,2px 描边的图标比字还重,层次会反 */}
      <Icon size={15} strokeWidth={1.75} aria-hidden className="flex-none" />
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
