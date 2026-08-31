import { useEffect, useState } from "react";
import { submitIntent, type IntentDraft } from "../api";
import type { AuditStatus } from "../../../contract/receipt";
import { AuditStatusView } from "./AuditStatus";
import { RefLink } from "./RefLink";
import { Button, Dialog, Segment } from "../ui";

/**
 * A structured quick composer for team/memory writes, applied
 * synchronously through the tunnel. Broader natural-language drafts for
 * area/goal/project are handled by a separate intent surface.
 */

/** Aligned with the shared intent contract's own content cap, whose
 authority lives on the private side. */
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


  useEffect(() => {
    if (!open) return;
    // resets from the draft on every open — a leftover conclusion from
    // last time is the easiest way to accidentally write it into the
    // wrong project
    setTarget(draft?.target ?? "memory");
    setSlug(draft?.slug ?? projects[0]?.slug ?? "");
    setTitle(draft?.title ?? "");
    setContent(draft?.content ?? "");
    setState({ kind: "idle" });
  }, [open, draft, projects]);
  if (!open) return null;

  // memory writes to per-project memory and has no landing spot without
  // a slug; team writes to a recommendation ledger and needs no slug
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
    <Dialog isOpen={open} onOpenChange={(next) => { if (!next) onClose(); }} title="记一条到大脑"
      description="通过既有写入路径记录项目记忆或团队建议；私域仍是最后一道闸。" size="large" placement="top">
        <div className="grid gap-3">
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
              <Button onPress={onClose}>知道了</Button>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-1.5">
                <Segment items={[{ key: "memory", label: "项目记忆" }, { key: "team", label: "团队" }]}
                  value={target} onChange={(next) => setTarget(next as IntentDraft["target"])} ariaLabel="记录目标" />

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
                autoFocus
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
    </Dialog>
  );
}
