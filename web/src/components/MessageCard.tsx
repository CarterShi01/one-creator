import { Check, Clock, Copy, ExternalLink, ListChecks, PenLine } from "lucide-react";
import { RefLink } from "./RefLink";
import { SeverityStripe, SeverityTag } from "./SeverityStripe";
import { useRefAction } from "../useRefAction";
import type { MessageItem } from "../types";

const ORIGIN_KIND_LABEL = { project: "项目", team: "团队", infra: "基础设施" } as const;

/**
 * 消息卡(§3 四字段):summary(为什么现在看)· evidence_ref(证据在哪)·
 * action_ref(操作在哪)· guide(到了做什么、完成回写什么)+ origin(老家,指回)。
 *
 * **动作面为什么长这样**:`actions` 降为**能做什么**的说明,不渲染成会 POST 的按钮 ——
 * 假按钮(点了什么也不会发生)是最伤信任的一种坏。一等按钮是「去处理」与「已处理」「稍后」。
 *
 * ⚠️ 2026-08-03 更正两点,别再按旧文推理:
 * ① 原文说「裁决 E 明说看板动作不在公网可写范围,服务端对 `MessageAction.endpoint`
 *    一律回 501」—— **两半都已不成立**。ADR 0063 裁决 E 已被 0071/0072/0083 推翻,
 *    看板七动作现在就在公网放行闭集里(`contract/board.ts::BOARD_ACTIONS`);
 *    那个 501 兜底也已删除(它其实是给**任何**未匹配的 `POST /api/*` 回一句
 *    「看板/网关动作只在私域控制面执行」,连打错的路径都这么答)。
 * ② `MessageItem.actions` **上下游从来没有填充过**(brain 的 `decision_queue` 只发
 *    summary/evidence_ref/action_ref/guide)。所以下面那段渲染是死分支。
 *    真正的动作入口是 `action_ref` = `cockpit://board/...`,见 `refs.ts::parseCockpitBoardAction`。
 */
export function MessageCard({
  item,
  selected,
  onDone,
  onSnooze,
  onNote,
  workItem,
  onOpenWorkItem,
}: {
  item: MessageItem;
  selected?: boolean;
  onDone: () => void;
  onSnooze: () => void;
  onNote?: () => void;
  /** 落点:这条消息说的是哪件事(派生指针,见 message-links.ts)。 */
  workItem?: { id: string; title: string };
  onOpenWorkItem?: (taskId: string) => void;
}) {
  // action_ref 优先;没有操作面就退回证据面(至少能到达现场)
  const target = item.action_ref ?? item.evidence_ref;
  const { navigable, hint, go } = useRefAction(target);

  return (
    <article
      className="oc-card gap-x-3 rounded-[10px] border py-[11px] pr-[13px]"
      data-selected={selected ? "true" : undefined}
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
          {/* origin 是**归属**(哪个项目/团队/基建),workItem 是**落点**(说的是哪件事)—— 两回事,各占一个标签 */}
          {workItem && (
            <span className="oc-tag" style={{ borderColor: "var(--accent-dim)", color: "var(--ink-dim)" }} title="这条消息落在这个工作项上">
              <ListChecks size={11} aria-hidden />
              {workItem.title}
            </span>
          )}
        </div>
        {item.guide && (
          <div className="mt-1 text-xs" style={{ color: "var(--muted)" }}>
            {item.guide}
          </div>
        )}
        {item.actions && item.actions.length > 0 && (
          /*
           * 不是按钮:这是"到了控制面能做什么"的说明。执行在私域,公网只指路。
           * 原来用的是全卡最弱的灰小字 —— 而它是整张卡里**产品价值最高的一句**
           * (告诉人下一步去哪里)。现在给它一个有边框的提示位,重量介于正文与脚注之间。
           */
          <p className="oc-controlplane" title="这些动作在私域控制面执行,公网面只指路">
            <span className="oc-eyebrow flex-none">控制面</span>
            <span className="min-w-0">{item.actions.map((a) => a.label).join(" / ")}</span>
          </p>
        )}
      </div>

      <div className="oc-card-actions">
        {/*
          一等动作只有一个。原来四个按钮一字排开,七张卡 = **28 个按钮同屏** ——
          动作密度一高,人反而不知道该按哪个,于是一个也不按。
          其余三个降为次级:静默时不占视觉,hover / 键盘选中 / 聚焦时才现身
          (Linear、Gmail 的行内动作都是这个规矩)。触屏无 hover,CSS 里恒显。
        */}
        <button
          type="button"
          onClick={go}
          title={
            navigable
              ? `打开 ${target.href}`
              : `复制 ${target.href}${hint ? ` —— ${hint}` : ""}`
          }
          className="oc-action-primary-btn action-primary"
        >
          {navigable ? <ExternalLink size={13} aria-hidden /> : <Copy size={13} aria-hidden />}
          {navigable ? "去处理" : "取引用"}
        </button>

        <div className="oc-card-secondary">
          <button type="button" onClick={onDone} className="oc-btn gap-1.5" title="从甲板收起(仅本机阅读状态,不改真相)· 快捷键 E">
            <Check size={13} aria-hidden />
            收起
          </button>
          <button
            type="button"
            onClick={onSnooze}
            className="oc-icon-btn grid place-items-center"
            title="压后 2 小时 · 快捷键 S"
            aria-label="稍后再看"
          >
            <Clock size={13} aria-hidden />
          </button>
          {onNote && (
            <button
              type="button"
              onClick={onNote}
              className="oc-icon-btn grid place-items-center"
              title="把结论写进这个项目的记忆(意图流)"
              aria-label="记一条到项目记忆"
            >
              <PenLine size={13} aria-hidden />
            </button>
          )}
          {/*
            PRODUCT-DESIGN §4.1 的 `continue`:回到产生它的工作项继续处理。
            这条早写在闭集里,一直没有落点 —— 消息与工作项之前没有任何指针。
            ★ 它**不改分诊状态**:跳过去不等于把这条收起来。
          */}
          {workItem && onOpenWorkItem && (
            <button
              type="button"
              onClick={() => onOpenWorkItem(workItem.id)}
              className="oc-icon-btn grid place-items-center"
              title={`回到工作项继续处理:${workItem.title}`}
              aria-label={`回到工作项:${workItem.title}`}
            >
              <ListChecks size={13} aria-hidden />
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
