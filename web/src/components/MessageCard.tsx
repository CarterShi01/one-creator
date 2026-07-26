import { useState } from "react";
import { RefLink } from "./RefLink";
import { SeverityStripe, SeverityTag } from "./SeverityStripe";
import type { MessageItem } from "../types";

const ORIGIN_KIND_LABEL = { project: "项目", team: "团队", infra: "基础设施" } as const;

/**
 * 消息卡(§3 四字段):summary(为什么现在看)· evidence_ref(证据在哪)·
 * action_ref(操作在哪)· guide(到了做什么、完成回写什么)+ origin(老家,指回)。
 *
 * **动作面为什么长这样**:裁决 E 明说看板/网关动作不在公网可写范围,服务端对
 * `MessageAction.endpoint` 一律回 501 并指路 action_ref。所以把 `actions` 渲染成会 POST
 * 的按钮是假按钮 —— 点了什么也不会发生,而这是最伤信任的一种坏。这里改成如实呈现:
 * `actions` 降为**能做什么**的说明,一等按钮是「去处理」(带你到控制面 / 把引用复制走)
 * 与「已处理」「稍后」(把这条从甲板上消掉)。
 */
export function MessageCard({
  item,
  selected,
  onDone,
  onSnooze,
  onNote,
}: {
  item: MessageItem;
  selected?: boolean;
  onDone: () => void;
  onSnooze: () => void;
  onNote?: () => void;
}) {
  const [copied, setCopied] = useState(false);

  // action_ref 优先;没有操作面就退回证据面(至少能到达现场)
  const target = item.action_ref ?? item.evidence_ref;
  // kanban:// repo:// memory:// brain-mcp:// 是**语义引用**,浏览器打不开 —— 只有 http(s) 能真跳
  const navigable = /^https?:\/\//i.test(target.href);

  async function handleGo() {
    if (navigable) {
      window.open(target.href, "_blank", "noopener,noreferrer");
      return;
    }
    try {
      await navigator.clipboard.writeText(target.href);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // 剪贴板被拒(非安全上下文等):href 本来就在卡面上摆着,人工选中即可
      setCopied(false);
    }
  }

  return (
    <article
      className="oc-card gap-x-3 rounded-[10px] border py-[11px] pr-[13px]"
      style={{
        borderColor: selected ? "var(--accent-dim)" : "var(--line)",
        background: "var(--panel2)",
        boxShadow: selected ? "0 0 0 1px var(--accent-dim)" : undefined,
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
          {/* 原来写"老家 · 项目 / one-creator"。「老家」是设计文档里的内部黑话,
              产品面上它就是一个归属标签,写成标签本身即可。 */}
          {item.origin && (
            <span className="oc-tag" style={{ borderColor: "var(--line2)" }} title={`归属${ORIGIN_KIND_LABEL[item.origin.kind]}`}>
              {item.origin.label}
            </span>
          )}
        </div>
        {item.guide && (
          <div className="mt-1 text-xs" style={{ color: "var(--muted)" }}>
            {item.guide}
          </div>
        )}
        {item.actions && item.actions.length > 0 && (
          // 不是按钮:这是"到了控制面能做什么"的说明。执行在私域,公网只指路。
          <div className="mt-1 text-xs" style={{ color: "var(--muted)" }} title="这些动作在私域控制面执行,公网面只指路">
            控制面 · {item.actions.map((a) => a.label).join(" / ")}
          </div>
        )}
      </div>

      <div className="oc-card-actions flex justify-end gap-[7px]">
        <button
          type="button"
          onClick={() => void handleGo()}
          className="action-primary min-h-[31px] rounded-lg border px-[11px] text-xs whitespace-nowrap"
        >
          {navigable ? "去处理" : copied ? "已复制引用" : "复制引用"}
        </button>
        <button
          type="button"
          onClick={onDone}
          title="从甲板消掉(仅本机阅读状态,不改真相)"
          className="min-h-[31px] rounded-lg border px-[11px] text-xs whitespace-nowrap"
          style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink-dim)" }}
        >
          已处理
        </button>
        <button
          type="button"
          onClick={onSnooze}
          title="压后 2 小时"
          className="min-h-[31px] rounded-lg border px-[11px] text-xs whitespace-nowrap"
          style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink-dim)" }}
        >
          稍后
        </button>
        {onNote && (
          <button
            type="button"
            onClick={onNote}
            title="把结论写进这个项目的记忆(意图流)"
            className="min-h-[31px] rounded-lg border px-[11px] text-xs whitespace-nowrap"
            style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink-dim)" }}
          >
            记一条
          </button>
        )}
      </div>
    </article>
  );
}
