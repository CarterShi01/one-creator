import { useCallback, useEffect, useState } from "react";
import { MessageSquare, Plus, Trash2 } from "lucide-react";
import { createSession, deleteSession, fetchSessionGroups } from "../api";
import type { SessionAnchor, SessionGroup, SessionRef } from "../../../contract/session";

const ANCHOR_LABEL: Record<SessionAnchor["kind"], string> = {
  project: "项目",
  workitem: "工作项",
  goal: "目标",
  area: "领域",
  idea: "想法",
};

function whenLabel(iso: string): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const mins = Math.floor((Date.now() - then) / 60000);
  if (mins < 1) return "刚刚";
  if (mins < 60) return `${mins} 分钟前`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} 小时前`;
  return `${Math.floor(hours / 24)} 天前`;
}

/**
 * Session history, grouped by anchor rather than a flat timeline.
 *
 * This is where it can beat a plain chat history: a long-lived
 * conversation is almost always about a specific object — a project, an
 * idea, a WorkItem — and once attached, every conversation about it can be
 * found again directly. A plain chat product can't do that, since it has
 * no object system — its flat list is a compromise, not a strength.
 *
 * An unattached session falls into the last group, sorted by recent
 * update — that group is the familiar flat-list usage, kept because
 * "just chatting" genuinely happens, but it's a fallback, not the main view.
 *
 * Honest boundaries: only the index and each turn's question text live
 * here. The answer body lives in the run store with a TTL; after it
 * expires, you can still see what was asked, but the answer is never
 * fabricated from elsewhere to fill the gap.
 */
export function SessionList({
  activeId,
  onOpen,
  reloadToken,
}: {
  activeId: string | null;
  onOpen: (id: string | null) => void;
  /** Refetches on any change — after a new turn, the list's preview and
  timestamp need to keep up. */
  reloadToken: number;
}) {
  const [groups, setGroups] = useState<SessionGroup[] | null>(null);
  const [failed, setFailed] = useState(false);

  const reload = useCallback(() => {
    fetchSessionGroups()
      .then((res) => {
        setGroups(res.groups);
        setFailed(false);
      })
      .catch(() => {
        // a failed fetch means no history surface, not no history — never
        // fake it with an empty array
        setGroups(null);
        setFailed(true);
      });
  }, []);

  useEffect(() => {
    reload();
  }, [reload, reloadToken]);

  const start = useCallback(async () => {
    try {
      const res = await createSession();
      onOpen(res.session.id);
      reload();
    } catch {
      setFailed(true);
    }
  }, [onOpen, reload]);

  const drop = useCallback(
    async (id: string) => {
      try {
        await deleteSession(id);
        if (activeId === id) onOpen(null);
        reload();
      } catch {
        setFailed(true);
      }
    },
    [activeId, onOpen, reload],
  );

  const item = (session: SessionRef) => (
    <div key={session.id} className="oc-sess-row">
      <button
        type="button"
        className="oc-sess-item"
        aria-pressed={activeId === session.id}
        onClick={() => onOpen(session.id)}
        title={session.preview || "未开始"}
      >
        <span className="truncate">{session.preview || "未开始"}</span>
        <span className="mt-0.5 block text-[10px]" style={{ color: "var(--muted)" }}>
          {whenLabel(session.updated_at)}
          {session.flow_ids.length > 0 ? ` · ${session.flow_ids.length} 个行动` : ""}
        </span>
      </button>
      <button
        type="button"
        className="oc-icon-btn flex-none"
        aria-label="删除这条会话"
        title="删除"
        onClick={() => void drop(session.id)}
      >
        <Trash2 size={12} aria-hidden />
      </button>
    </div>
  );

  return (
    <section className="grid content-start gap-2" aria-label="会话历史">
      <div className="flex items-center justify-between gap-2">
        <span
          className="text-[10px] font-bold uppercase tracking-wider"
          style={{ color: "var(--muted)" }}
        >
          会话
        </span>
        <button type="button" className="oc-icon-btn" aria-label="开一条新会话" title="新会话" onClick={() => void start()}>
          <Plus size={13} aria-hidden />
        </button>
      </div>

      {failed && (
        <span className="text-[11px]" style={{ color: "var(--warn)" }}>
          会话索引不可用 —— 这里不拿空列表冒充"没有历史"。
        </span>
      )}

      {groups?.length === 0 && (
        <span className="text-[11px]" style={{ color: "var(--muted)" }}>
          还没有会话。点 + 开一条,或直接在右边选个行动开始。
        </span>
      )}

      {groups?.map((group) => (
        <div key={group.anchor ? `${group.anchor.kind}:${group.anchor.slug}` : "__free"} className="grid gap-1">
          <span className="px-0.5 text-[10px]" style={{ color: "var(--muted)" }}>
            {group.anchor
              ? `${ANCHOR_LABEL[group.anchor.kind]} · ${group.anchor.label ?? group.anchor.slug}`
              : "未挂靠"}
          </span>
          {group.sessions.map(item)}
        </div>
      ))}

      {groups === null && !failed && (
        <span className="flex items-center gap-1.5 text-[11px]" style={{ color: "var(--muted)" }}>
          <MessageSquare size={12} aria-hidden />
          正在取会话…
        </span>
      )}
    </section>
  );
}
