import { useState } from "react";
import { Check, Clock, Copy, ExternalLink, ListChecks, PenLine } from "lucide-react";
import { RefLink } from "./RefLink";
import { SeverityStripe, SeverityTag } from "./SeverityStripe";
import { useRefAction } from "../useRefAction";
import { applyBoardAction } from "../api";
import type { BoardActionRequest } from "../../../contract/board";
import type { MessageItem } from "../types";

const ORIGIN_KIND_LABEL = { project: "项目", team: "团队", infra: "基础设施" } as const;

/**
 * 消息卡(§3 四字段):summary(为什么现在看)· evidence_ref(证据在哪)·
 * action_ref(操作在哪)· guide(到了做什么、完成回写什么)+ origin(老家,指回)。
 *
 * **动作面为什么长这样**:一等按钮是「去处理」与「已处理」「稍后」。
 * `actions` 分两种命运,判据是**它到底能不能真的做成事**:
 *   · **有 `payload`** → 真按钮,POST 回 `/api/board/action`。今天唯一的来源是**待人项**
 *     (HITL):它自带一个明确的动作闭集(ACP 的 options / 一段文本),
 *     而且座舱与 `/next` 打的是**同一个** brain 工具 `work_respond`。
 *   · **无 `payload`** → 仍然只是"到了控制面能做什么"的说明文字。
 * 假按钮(点了什么也不会发生)是最伤信任的一种坏 —— 所以判据是 payload 在不在,
 * 而不是"看起来像不像一个动作"。
 *
 * ⚠️ 2026-08-03 更正两点,别再按旧文推理:
 * ① 原文说「裁决 E 明说看板动作不在公网可写范围,服务端对 `MessageAction.endpoint`
 *    一律回 501」—— **两半都已不成立**。ADR 0063 裁决 E 已被 0071/0072/0083 推翻,
 *    看板七动作现在就在公网放行闭集里(`contract/board.ts::BOARD_ACTIONS`);
 *    那个 501 兜底也已删除(它其实是给**任何**未匹配的 `POST /api/*` 回一句
 *    「看板/网关动作只在私域控制面执行」,连打错的路径都这么答)。
 * ② 旧文说「`MessageItem.actions` 上下游从来没有填充过、下面那段渲染是死分支」——
 *    **2026-08-06 起不再成立**:待人项(`panel/src/project.ts::fromPending`)会填充它,
 *    并且带 `payload`。`action_ref`(`cockpit://board/...`)仍是其余消息的入口,两者并存。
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

  // 判据是 **payload 在不在**,不是"看起来像不像动作" —— 见组件顶部那段。
  const decidable = (item.actions ?? []).filter((a) => a.payload != null);
  const advisory = (item.actions ?? []).filter((a) => a.payload == null);
  const needsText = decidable.some((a) => a.needsText);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function respond(action: (typeof decidable)[number]) {
    setBusy(true);
    setError(null);
    try {
      const body = {
        ...(action.payload as Record<string, unknown>),
        ...(action.needsText ? { text: answer.trim() } : {}),
      } as unknown as BoardActionRequest;
      const out = await applyBoardAction(body);
      if (out.ok === false) {
        // stale = 这条已经被另一个面答过了。**这不是错误,是两面对等的正常结果** ——
        // 但必须说出来,否则人会以为自己那一下没生效而重复点。
        setError(out.note ?? "这条已经被处理过了,刷新后再看。");
        return;
      }
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "答复没送出去");
    } finally {
      setBusy(false);
    }
  }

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
        {decidable.length > 0 && (
          /* 真按钮:待人项自带动作闭集,点下去会真的 POST(见组件顶部那段判据)。 */
          <div className="oc-hitl-actions">
            {needsText && (
              <input
                type="text"
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
                placeholder="你的答复"
                aria-label="你的答复"
                className="oc-hitl-input"
                disabled={busy}
              />
            )}
            {decidable.map((a) => (
              <button
                key={a.label}
                type="button"
                disabled={busy || (a.needsText && !answer.trim())}
                onClick={() => respond(a)}
                className={a.primary ? "oc-action-primary-btn" : "oc-action-btn"}
                title={a.needsText ? "先写一句答复" : a.label}
              >
                {a.label}
              </button>
            ))}
            {error && (
              /* 失败必须说出来 —— 静默失败会让人以为已经答过了。 */
              <span className="oc-hitl-error" role="alert">{error}</span>
            )}
          </div>
        )}
        {advisory.length > 0 && (
          /*
           * 不是按钮:这是"到了控制面能做什么"的说明。执行在私域,公网只指路。
           * 原来用的是全卡最弱的灰小字 —— 而它是整张卡里**产品价值最高的一句**
           * (告诉人下一步去哪里)。现在给它一个有边框的提示位,重量介于正文与脚注之间。
           */
          <p className="oc-controlplane" title="这些动作在私域控制面执行,公网面只指路">
            <span className="oc-eyebrow flex-none">控制面</span>
            <span className="min-w-0">{advisory.map((a) => a.label).join(" / ")}</span>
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
