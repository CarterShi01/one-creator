import { useEffect, useRef, useState } from "react";
import { submitIntent, type IntentDraft } from "../api";
import type { AuditStatus } from "../../../contract/receipt";
import { AuditStatusView } from "./AuditStatus";
import { RefLink } from "./RefLink";

/**
 * team / memory 的结构化快捷撰写器。ADR-0072 后写入走隧道同步应用;
 * 更广的 area / goal / project 自然语言草案由右侧 Intent Rail 承担。
 */

/** 与 `contract/intent.ts` 的 MAX_CONTENT 对齐(权威在私域 dumper/intents.py)。 */
const MAX_CONTENT = 20000;

export interface ComposerDraft {
  target: IntentDraft["target"];
  slug?: string;
  title?: string;
  content?: string;
  sourceRef?: string;
}

export function IntentComposer({
  open,
  draft,
  projects,
  onClose,
  onRecordWritten,
}: {
  open: boolean;
  draft: ComposerDraft | null;
  projects: { slug: string; title: string }[];
  onClose: () => void;
  onRecordWritten?: () => void;
}) {
  const [target, setTarget] = useState<IntentDraft["target"]>("memory");
  const [slug, setSlug] = useState("");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [state, setState] = useState<
    { kind: "idle" } | { kind: "sending" } | { kind: "sent"; id: string; audit?: AuditStatus } | { kind: "error"; message: string }
  >({ kind: "idle" });

  const contentRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!open) return;
    // 每次召唤都从 draft 重置:残留上一条结论最容易写串项目
    setTarget(draft?.target ?? "memory");
    setSlug(draft?.slug ?? projects[0]?.slug ?? "");
    setTitle(draft?.title ?? "");
    setContent(draft?.content ?? "");
    setState({ kind: "idle" });
    contentRef.current?.focus();
  }, [open, draft, projects]);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  // memory 走逐项目记忆,没有 slug 就没有落点;team 落推荐台账,不需要 slug
  const needsSlug = target === "memory";
  const ready = content.trim().length > 0 && (!needsSlug || slug.length > 0) && state.kind !== "sending";

  async function send() {
    setState({ kind: "sending" });
    try {
      const res = await submitIntent({
        target,
        content: content.trim(),
        slug: needsSlug ? slug : undefined,
        title: title.trim() || undefined,
        source_ref: needsSlug ? draft?.sourceRef : undefined,
      });
      setState({ kind: "sent", id: res.id, audit: res.audit });
      if (res.audit?.state === "recorded") onRecordWritten?.();
    } catch (e) {
      setState({ kind: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }

  return (
    <div
      className="fixed inset-0 grid place-items-start justify-center pt-[78px]"
      style={{ background: "rgba(0,0,0,.42)" }}
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="记一条到大脑"
        className="w-[min(640px,calc(100vw-28px))] overflow-hidden rounded-xl border"
        style={{ borderColor: "var(--line2)", background: "var(--panel)", boxShadow: "0 30px 80px -40px rgba(0,0,0,.8)" }}
      >
        <div className="flex items-center justify-between gap-3 border-b px-4 py-3" style={{ borderColor: "var(--line)" }}>
          <strong style={{ color: "var(--ink)" }}>记一条到大脑</strong>
          <kbd className="mono rounded-[5px] border px-1.5 py-0.5 text-[11px]" style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}>
            Esc
          </kbd>
        </div>

        <div className="grid gap-3 px-4 pt-3 pb-4">
          {state.kind === "sent" ? (
            <div className="grid gap-2">
              <p className="m-0" style={{ color: "var(--ok)" }}>
                已应用 · <span className="mono text-xs">{state.id}</span>
              </p>
              <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
                私域已经重新校验并经既有写入路径落盘;失败会直接报错,不会进入无人回放的等待队列。
              </p>
              <AuditStatusView
                audit={state.audit}
                onChange={(audit) => {
                  setState((current) => current.kind === "sent" ? { ...current, audit } : current);
                  if (audit.state === "recorded") onRecordWritten?.();
                }}
              />
              <button
                type="button"
                onClick={onClose}
                className="w-fit rounded-lg border px-2.5 py-1.5 text-xs"
                style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}
              >
                知道了
              </button>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    { key: "memory", label: "项目记忆" },
                    { key: "team", label: "团队" },
                  ] as const
                ).map((t) => {
                  const active = target === t.key;
                  return (
                    <button
                      key={t.key}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setTarget(t.key)}
                      className="oc-chip"
                    >
                      {t.label}
                    </button>
                  );
                })}

                {needsSlug && (
                  <select
                    value={slug}
                    onChange={(e) => setSlug(e.target.value)}
                    aria-label="写到哪个项目的记忆"
                    className="mono h-[30px] rounded-lg border px-2 text-xs"
                    style={{ borderColor: "var(--line2)", background: "var(--panel2)", color: "var(--ink-dim)" }}
                  >
                    {projects.map((p) => (
                      <option key={p.slug} value={p.slug}>
                        {p.slug}
                      </option>
                    ))}
                  </select>
                )}
              </div>

              {needsSlug && draft?.sourceRef && (
                <div className="flex flex-wrap items-center gap-2 text-xs" style={{ color: "var(--muted)" }}>
                  <span>来源</span>
                  <RefLink refItem={{ label: draft.sourceRef, href: draft.sourceRef }} />
                </div>
              )}

              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="标题(可选)"
                aria-label="标题"
                className="rounded-lg border px-2.5 py-2 outline-none"
                style={{ borderColor: "var(--line2)", background: "var(--panel2)", color: "var(--ink)" }}
              />

              <textarea
                ref={contentRef}
                value={content}
                onChange={(e) => setContent(e.target.value.slice(0, MAX_CONTENT))}
                rows={6}
                placeholder="结论 / 决定 / 教训 —— 会改变未来决策的那一句,而不是流水账"
                aria-label="正文"
                className="resize-y rounded-lg border px-2.5 py-2 outline-none"
                style={{ borderColor: "var(--line2)", background: "var(--panel2)", color: "var(--ink)" }}
              />

              {state.kind === "error" && (
                <p className="m-0 text-xs" style={{ color: "var(--warn)" }}>
                  {state.message}
                </p>
              )}

              <div className="flex items-center justify-between gap-3">
                <small style={{ color: "var(--muted)" }}>确认后穿隧道写入,私域仍是最后一道闸</small>
                <button
                  type="button"
                  disabled={!ready}
                  onClick={() => void send()}
                  className="action-primary min-h-[31px] rounded-lg border px-[11px] text-xs disabled:opacity-40"
                >
                  {state.kind === "sending" ? "应用中…" : "确认应用"}
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
