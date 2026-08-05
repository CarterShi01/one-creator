import { useEffect, useState } from "react";
import {
  Archive, CheckCircle2, CircleSlash2, LoaderCircle, MessageSquareText, X,
} from "lucide-react";
import type {
  BoardActionRequest,
  BoardCardDetail,
} from "../../../contract/board";
import { ApiError, applyBoardAction, fetchBoardCard } from "../api";

export function BoardCardDrawer({ board, cardId, canWrite, onClose, onChanged }: {
  board: string;
  cardId: string;
  canWrite: boolean;
  onClose: () => void;
  onChanged: () => void;
}) {
  const [detail, setDetail] = useState<BoardCardDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [result, setResult] = useState("");
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState<BoardActionRequest | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [noticeTone, setNoticeTone] = useState<"ok" | "warn">("ok");

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);
    setDetail(null);
    void fetchBoardCard(board, cardId).then((value) => {
      if (current) setDetail(value);
    }).catch((caught) => {
      /*
       * 404 要说人话。卡详情端点只认得**出现在当前可见执行图里**的卡
       * (panel `boardCardVisible`),而快照是轮询来的:卡被归档、改挂到别的 root、
       * 或被图截断挤出去之后,本地快照里还留着它,点下去就是 404。
       * 不翻译的话这里会原样渲染后端的 `not_found` —— 一个没人看得懂的词。
       */
      if (!current) return;
      setError(caught instanceof ApiError && caught.status === 404
        ? "这张卡已不在当前可见执行图中 —— 本地快照可能过期了,刷新再试。"
        : caught instanceof Error ? caught.message : String(caught));
    }).finally(() => {
      if (current) setLoading(false);
    });
    return () => { current = false; };
  }, [board, cardId]);

  const preview = (action: BoardActionRequest["action"]): void => {
    if (!detail) return;
    setNotice(null);
    if (action === "board.comment" && comment.trim()) {
      setPending({ action, board, task_id: cardId, body: comment.trim() });
    } else if (action === "board.complete" && detail.run_id != null && result.trim()) {
      setPending({
        action, board, task_id: cardId, result: result.trim(), expected_run_id: detail.run_id,
      });
    } else if (action === "board.block" && detail.run_id != null && reason.trim()) {
      setPending({
        action, board, task_id: cardId, reason: reason.trim(), expected_run_id: detail.run_id,
      });
    } else if (action === "board.cancel") {
      setPending({ action, board, task_id: cardId });
    }
  };

  const confirm = async (): Promise<void> => {
    if (!pending || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const outcome = await applyBoardAction(pending);
      if (outcome.stale) {
        setNoticeTone("warn");
        setNotice(outcome.note ?? "这张卡已被推进，请刷新后重新决定。");
      } else if (!outcome.ok) {
        setError(outcome.note ?? "看板权威拒绝了这次动作");
      } else {
        setNoticeTone("ok");
        setNotice("动作已由 Hermes 权威应用。");
        setComment("");
        setResult("");
        setReason("");
      }
      setPending(null);
      onChanged();
      // A read after the single write is a refresh, never an action retry.
      const refreshed = await fetchBoardCard(board, cardId).catch(() => null);
      if (refreshed) setDetail(refreshed);
    } catch (caught) {
      const message = caught instanceof ApiError && caught.status === 404
        ? "这张卡已不在当前可见执行图中"
        : caught instanceof Error ? caught.message : String(caught);
      setError(message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="oc-boarddrawer-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <aside className="oc-boarddrawer" role="dialog" aria-modal="true" aria-labelledby="board-card-title">
        <header className="oc-drawer-head">
          <div className="min-w-0">
            <span className="oc-eyebrow">{board} · Card {cardId}</span>
            <h2 id="board-card-title" className="mt-1 truncate text-[16px] font-semibold">
              {detail?.title ?? "Card 详情"}
            </h2>
          </div>
          <button type="button" className="oc-icon-btn" onClick={onClose} aria-label="关闭 Card 详情" title="关闭">
            <X size={16} aria-hidden />
          </button>
        </header>

        <div className="oc-drawer-body">
          {loading && <div className="flex items-center gap-2"><LoaderCircle size={14} className="animate-spin" aria-hidden />正在按需读取…</div>}
          {error && <p className="m-0 text-xs" role="alert" style={{ color: "var(--warn)" }}>{error}</p>}
          {notice && <p className="m-0 text-xs" role="status" style={{ color: noticeTone === "warn" ? "var(--warn)" : "var(--ok)" }}>{notice}</p>}

          {detail && (
            <>
              <div className="flex flex-wrap gap-2">
                <span className="oc-tag">{detail.status}</span>
                <span className="oc-tag">@{detail.assignee ?? "未指派"}</span>
                <span className="oc-tag mono">run {detail.run_id ?? "—"}</span>
              </div>
              <DetailText label="正文" value={detail.body} />
              <DetailText label="结果" value={detail.result} />

              <section className="grid gap-1.5" aria-label="Card 评论">
                <span className="oc-eyebrow">评论 · {detail.comments.length}</span>
                {detail.comments.length === 0 && <span style={{ color: "var(--muted)" }}>暂无</span>}
                {detail.comments.map((item, index) => (
                  <div key={`${item.author}:${index}`} className="border-l-2 pl-2" style={{ borderColor: "var(--line2)" }}>
                    <strong>{item.author}</strong>
                    <p className="m-0 whitespace-pre-wrap leading-5">{item.body}</p>
                  </div>
                ))}
              </section>

              {detail.attachments.length > 0 && (
                <section className="grid gap-1.5" aria-label="Card 附件">
                  <span className="oc-eyebrow">附件</span>
                  {detail.attachments.map((item) => (
                    <span key={item.filename}>{item.filename} · {item.content_type} · {item.size} B</span>
                  ))}
                </section>
              )}

              {canWrite ? (
                <section className="grid gap-3 border-t pt-3" aria-label="Card 动作" style={{ borderColor: "var(--line)" }}>
                  <span className="oc-eyebrow">推进 Card</span>
                  <ActionInput label="评论" value={comment} onChange={setComment} rows={2}
                    actionLabel="预览评论" icon={MessageSquareText}
                    disabled={!comment.trim()} onPreview={() => preview("board.comment")} />
                  <ActionInput label="完成结果" value={result} onChange={setResult} rows={3}
                    actionLabel="预览完成" icon={CheckCircle2}
                    disabled={detail.run_id == null || !result.trim()} onPreview={() => preview("board.complete")} />
                  <ActionInput label="阻塞原因" value={reason} onChange={setReason} rows={2}
                    actionLabel="预览阻塞" icon={CircleSlash2}
                    disabled={detail.run_id == null || !reason.trim()} onPreview={() => preview("board.block")} />
                  {detail.run_id == null && <span className="text-xs" style={{ color: "var(--muted)" }}>当前没有活跃 run，不能完成或阻塞。</span>}
                  <button type="button" className="oc-btn w-fit" onClick={() => preview("board.cancel")}>
                    <Archive size={13} aria-hidden />预览取消
                  </button>
                </section>
              ) : (
                <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>当前身份只读。</p>
              )}
            </>
          )}
        </div>

        {pending && (
          <footer className="oc-boarddrawer-preview" role="region" aria-label="动作预览">
            <div>
              <span className="oc-eyebrow">确认前预览</span>
              <strong className="mt-1 block">{ACTION_LABEL[pending.action]}</strong>
              <span className="mono text-[11px]">{pending.board}/{pending.task_id}</span>
              {actionContent(pending) && <p className="mb-0 mt-2 whitespace-pre-wrap text-xs">{actionContent(pending)}</p>}
            </div>
            <div className="flex gap-2">
              <button type="button" className="oc-btn" disabled={submitting} onClick={() => setPending(null)}>返回修改</button>
              <button type="button" className="oc-btn action-primary" disabled={submitting} onClick={() => void confirm()}>
                {submitting ? "执行中…" : "确认执行"}
              </button>
            </div>
          </footer>
        )}
      </aside>
    </div>
  );
}

const ACTION_LABEL: Record<BoardActionRequest["action"], string> = {
  "board.comment": "追加评论",
  "board.complete": "完成 Card",
  "board.block": "阻塞 Card",
  "board.cancel": "取消 Card",
  "board.unblock": "放行 Card",
  "board.reassign": "改指派",
  "board.priority": "改优先级",
  "board.respond": "回答待人项",
};

function actionContent(action: BoardActionRequest): string {
  if (action.action === "board.comment") return action.body;
  if (action.action === "board.complete") return action.result;
  if (action.action === "board.block") return action.reason;
  if (action.action === "board.unblock") {
    // 说清它落在哪一格 —— 放行 ≠ 立刻有手接,依赖没满足时它停在 todo。
    return action.reason
      ? `放行该卡:${action.reason}\n解阻后按依赖决定进 ready 还是继续等父卡。`
      : "放行该卡;解阻后按依赖决定进 ready 还是继续等父卡,再由 dispatcher 派。";
  }
  if (action.action === "board.respond") {
    // 待人项是**执行体无关**的:这里只说人给了什么,不提 ACP/Hermes/CC —— 那是恢复层的事。
    return action.option_id
      ? `回答待人项 ${action.request_id}:选了 ${action.option_id}`
      : `回答待人项 ${action.request_id}:${action.text ?? ""}`;
  }
  if (action.action === "board.reassign") return `改指派给:${action.assignee}`;
  if (action.action === "board.priority") {
    return `优先级改为 ${action.priority}(1=最高 … 5=最低,0=未定级)`;
  }
  return "归档 Card 并关闭当前 run；迟到写入将被拒绝。";
}

function DetailText({ label, value }: { label: string; value: string | null }) {
  return (
    <section className="grid gap-1.5" aria-label={`Card ${label}`}>
      <span className="oc-eyebrow">{label}</span>
      <p className="m-0 whitespace-pre-wrap leading-5" style={{ color: value ? "var(--ink)" : "var(--muted)" }}>
        {value || "暂无"}
      </p>
    </section>
  );
}

function ActionInput({ label, value, onChange, rows, actionLabel, icon: Icon, disabled, onPreview }: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  rows: number;
  actionLabel: string;
  icon: typeof MessageSquareText;
  disabled: boolean;
  onPreview: () => void;
}) {
  return (
    <label className="grid gap-1.5">
      <span>{label}</span>
      <textarea rows={rows} value={value} onChange={(event) => onChange(event.target.value)} />
      <button type="button" className="oc-btn w-fit" disabled={disabled} onClick={onPreview}>
        <Icon size={13} aria-hidden />{actionLabel}
      </button>
    </label>
  );
}