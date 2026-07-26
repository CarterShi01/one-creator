import { RefLink } from "./RefLink";
import { SeverityStripe, SeverityTag } from "./SeverityStripe";
import type { MessageItem } from "../types";

const ORIGIN_KIND_LABEL = { project: "项目", team: "团队", infra: "基础设施" } as const;

/**
 * 消息卡(§3 四字段):summary(为什么现在看)· evidence_ref(证据在哪)·
 * action_ref(操作在哪)· guide(到了做什么、完成回写什么)+ origin(老家,指回)。
 *
 * actions 是**路由到既有控制面**的按钮(§8),不是前端直写真相 —— 接线在 M6。
 */
export function MessageCard({ item }: { item: MessageItem }) {
  return (
    <article
      className="grid min-h-[86px] items-center gap-x-3 rounded-[10px] border py-[11px] pr-[13px]"
      style={{
        gridTemplateColumns: "4px minmax(0,1fr) auto",
        borderColor: "var(--line)",
        background: "var(--panel2)",
      }}
    >
      <SeverityStripe severity={item.severity} />

      <div className="min-w-0">
        <SeverityTag severity={item.severity} />
        <div className="my-[3px] font-semibold" style={{ color: "var(--ink)" }}>
          {item.summary}
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs" style={{ color: "var(--muted)" }}>
          <RefLink refItem={item.evidence_ref} />
          {item.action_ref && <RefLink refItem={item.action_ref} />}
          {item.origin && (
            <span>
              老家 · {ORIGIN_KIND_LABEL[item.origin.kind]} / {item.origin.label}
            </span>
          )}
        </div>
        {item.guide && (
          <div className="mt-1 text-xs" style={{ color: "var(--muted)" }}>
            {item.guide}
          </div>
        )}
      </div>

      {item.actions && item.actions.length > 0 && (
        <div className="flex justify-end gap-[7px]">
          {item.actions.map((a) => (
            <button
              key={a.label}
              type="button"
              className={`min-h-[31px] rounded-lg border px-[11px] text-xs whitespace-nowrap${a.primary ? " action-primary" : ""}`}
              style={
                a.primary
                  ? undefined
                  : { borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink-dim)" }
              }
            >
              {a.label}
            </button>
          ))}
        </div>
      )}
    </article>
  );
}
