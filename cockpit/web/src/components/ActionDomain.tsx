import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CircleAlert, Loader2, Zap } from "lucide-react";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { AgentChat } from "./AgentChat";
import { SessionList } from "./SessionList";
import { useToast } from "../toast";
import { ApiError, captureNote, fetchActionFlows } from "../api";
import { useParam } from "../url";
import type { ActionFlowDescriptor } from "../../../contract/action-flow";
import type { SemanticDomain } from "../../../contract/semantic";
import type { NoteCaptureResult } from "../../../contract/notebook";
import type { NavKey } from "../nav";

/**
 * Human-readable names for the nine domains, reusing the existing semantic
 * domain enum rather than inventing a second classification.
 *
 * The left column groups by domain instead of a flat list because actions
 * will keep growing in number, and a flat list grows linearly with the
 * count — exactly what a fixed founder-attention budget is meant to guard
 * against. Grouped, what grows is items within a group; the group count
 * stays fixed at nine.
 */
const DOMAIN_LABEL: Record<SemanticDomain, string> = {
  goal: "目标",
  project: "项目",
  task: "任务",
  team: "团队",
  infra: "基础设施",
  cockpit: "座舱",
  memory: "记忆",
  context: "上下文",
  system: "系统",
};

/**
 * The action plane: active, the opposite direction from the passive message
 * deck.
 *
 * The deck compresses unbounded system state into an exception a person can
 * decide on at a glance. This plane amplifies a vague sentence into
 * structured context with intent most salient, for an agent to consume.
 *
 * Three invariants, each backed by a section of this file:
 *
 * An action with no landing effect must not exist — the contract layer
 * asserts this once at panel startup, so this file only renders, and a
 * button that does nothing when clicked can never appear.
 *
 * The canvas is an unsaved proposal, not an editor — the textarea below has
 * no file tree, no naming, no history; its endpoint is commit, not save.
 * Once committed, the body's ownership transfers to the private side
 * immediately and the cockpit no longer holds it, so after commit only a
 * non-navigable reference is kept.
 *
 * Adding an entry point never adds a write authority — commit hits the
 * existing write path, nothing new.
 *
 * Why an unreachable backend says so plainly instead of degrading into a
 * forced answer: an action needing multiple turns, memory, and skills routes
 * through a relay to an external gateway. If that link is down, say so — a
 * local small model faking an answer is worse than no answer. Same spirit as
 * the nil/empty/zero three-state discipline used in the snapshot.
 */
export function ActionDomain({
  view,
  selection,
  onLaunchProject,
}: {
  /** The current view — affects ordering only (affinity pinned to top), never visibility. */
  view: NavKey;
  /** The currently selected object, carried into a note as free provenance —
  three weeks later you still know what you were looking at. */
  selection?: string;
  /** "New project" reuses the existing creator — the write path already
  exists, this action is just another entry point to it. */
  onLaunchProject?: () => void;
  // note: removed along with the local orchestrator — this plane no longer
  // has a conversation spontaneously producing a ui.* action
}) {
  const [flows, setFlows] = useState<ActionFlowDescriptor[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  /**
   * A promotion seed: the floating panel's sentence carried over verbatim.
   *
   * Kept in the URL, not component memory — shareable, back-navigable, and
   * avoids a second source of truth for "what was just said." Cleared once
   * consumed: a one-time handoff, not this plane's state — left alone it
   * would resurrect on the next open.
   */
  const [seed, setSeed] = useParam("seed");
  /**
   * The current session. Empty means not started yet — a session is never
   * created just by clicking an action, or every click would leave behind
   * another empty session and history would become a junkyard. A session is
   * created only when the first turn is actually sent, or explicitly by
   * clicking + in the left column.
   */
  const [sessionId, setSessionId] = useState<string | null>(null);
  const sessionReload = 0;   // a session-list refresh token: with the local orchestrator gone, there is
// no callback source for "a turn was just recorded"

  useEffect(() => {
    let alive = true;
    fetchActionFlows(view)
      .then((res) => {
        if (!alive) return;
        setFlows(res.flows);
        setFailed(false);
      })
      .catch(() => {
        if (!alive) return;
        // a failed catalog fetch means this plane has no content, not an empty
        // catalog — never fake it with an empty array
        setFlows(null);
        setFailed(true);
      });
    return () => {
      alive = false;
    };
  }, [view]);

  // arriving with a seed lands directly on the zero-friction capture tab —
  // intent is never guessed, since a captured thought is the only outcome
  // that is never wrong (keeping it always beats losing it), while every
  // other action has real side effects and cannot be chosen on someone's
  // behalf
  useEffect(() => {
    if (seed && activeId === null) setActiveId("notebook.capture.fleeting");
  }, [seed, activeId]);

  const active = useMemo(
    () => flows?.find((flow) => flow.id === activeId) ?? null,
    [flows, activeId],
  );

  /**
   * Grouped by domain, preserving the server's own within-group ordering
   * (affinity pinned to top, then stable id order).
   *
   * Group order follows the rank of that group's foremost entry, so the
   * domain most relevant to the current view naturally floats to the top,
   * rather than a fixed domain order overriding the affinity ranking.
   */
  const grouped = useMemo(() => {
    if (!flows) return null;
    const buckets = new Map<SemanticDomain, ActionFlowDescriptor[]>();
    for (const flow of flows) {
      const bucket = buckets.get(flow.domain);
      if (bucket) bucket.push(flow);
      else buckets.set(flow.domain, [flow]);
    }
    return [...buckets.entries()];
  }, [flows]);

  if (failed) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="行动" />
        <EmptyState
          icon={CircleAlert}
          tone="bad"
          title="行动目录不可用"
          hint="面板服务没能给出行动闭集。这里不会拿一份猜出来的菜单冒充可用动作。"
        />
      </section>
    );
  }

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="行动" />
      <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
        收件箱是系统对你说话,这里是你对系统说话。每一个行动都有明确落点 —— 跑完必然有东西落在私域。
      </p>

      <div className="oc-act-layout">
        {/* ── action column ──────────────────────────────────────── */}
        <nav className="grid content-start gap-3" aria-label="行动专栏">
          {flows === null && (
            <span className="text-xs" style={{ color: "var(--muted)" }}>
              正在取行动目录…
            </span>
          )}
          {grouped?.map(([domain, items]) => (
            <div key={domain} className="grid gap-1.5">
              <span
                className="px-0.5 text-[10px] font-bold uppercase tracking-wider"
                style={{ color: "var(--muted)" }}
              >
                {DOMAIN_LABEL[domain]}
              </span>
              {items.map((flow) => {
                // note: this used to gray out the backend tab entirely based on a
                // static availability flag. Reachability should not be
                // pre-judged by a static flag — on relay failure the chat
                // component states plainly which of four cases it is
                // (unconfigured / missing key / unreachable / run failed),
                // which carries far more information than a grayed button
                // and never blocks a person out while the backend is
                // actually alive
                return (
                  <button
                    key={flow.id}
                    type="button"
                    className="oc-act-item"
                    aria-pressed={activeId === flow.id}
                    onClick={() => setActiveId(flow.id === activeId ? null : flow.id)}
                    title={flow.when}
                  >
                    <span className="flex items-center gap-2">
                      <Zap size={13} aria-hidden style={{ color: "var(--muted)" }} className="flex-none" />
                      <strong className="truncate">{flow.label}</strong>
                      {flow.direct_commit && <span className="oc-tag">直提</span>}
                      {flow.runtime === "hermes" && <span className="oc-tag">后台</span>}
                    </span>
                    <span className="mt-1 block text-[11px] leading-snug" style={{ color: "var(--muted)" }}>
                      {flow.when}
                    </span>
                  </button>
                );
              })}
            </div>
          ))}
          {flows?.length === 0 && (
            <EmptyState
              icon={Zap}
              tone="good"
              title="当前身份没有可用行动"
              hint="行动目录按 principal 过滤;这不是错误。"
            />
          )}

          {/*
            session history sits below the action column, not above it — this
            plane's subject is "what do I do now," and history is looking
            back. A chat product puts history on top because it has nothing
            else to put there.
          */}
          <div className="mt-1 border-t pt-3" style={{ borderColor: "var(--line)" }}>
            <SessionList
              activeId={sessionId}
              onOpen={setSessionId}
              reloadToken={sessionReload}
            />
          </div>
        </nav>

        {/* ── canvas: an unsaved proposal ───────────────────────────── */}
        <div className="min-w-0">
          {active === null && (
            <div className="oc-act-card">
              <strong style={{ color: "var(--ink)" }}>直接问后台</strong>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                左边的行动是**引导**(声明了出口的固定三段);不选也行 ——
                下面直接接的是**后台那个 agent**,它有全部数据与工具。
                座舱本身只做导航与讲解,不在这里假装干活。
              </span>
              <AgentChat />
            </div>
          )}

          {/*
            dispatch keys off contract fields, never a hardcoded id — adding
            an action should never require coming back to edit an if-chain
            here. `direct_commit` is zero-friction direct submit (typing is
            committing, skipping the three-stage flow); every other panel
            action goes through multi-turn dialogue (clarify, draft, confirm
            landing).
          */}
          {active?.direct_commit && (
            <CaptureCanvas
              view={view}
              selection={selection}
              seed={seed}
              onSeedConsumed={() => setSeed("")}
            />
          )}

          {/*
            the zero-model tab (deterministic runtime): no chat, a form
            directly. area/category/related-goal should all be prefilled
            dropdowns, not typing — the number of fields is this plane's
            friction. This used to mount a local-orchestrator-driven
            conversation component, removed along with that orchestrator.
          */}
          {active && !active.direct_commit && active.runtime === "panel" && (
            <div className="oc-act-card">
              <strong style={{ color: "var(--ink)" }}>{active.label}</strong>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                {active.when}
              </span>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                这一档**零模型** —— 该填的字段都能从当前快照预填,不必先聊一轮。
              </span>
              {active.id === "project.create" && (
                <div className="flex justify-end">
                  <button
                    type="button"
                    className="oc-btn"
                    disabled={!onLaunchProject}
                    onClick={() => onLaunchProject?.()}
                  >
                    打开创建器
                  </button>
                </div>
              )}
              <span className="text-[11px]" style={{ color: "var(--muted)" }}>
                出口:{active.commits.join(" / ")}
              </span>
            </div>
          )}

          {/*
            the backend tab (agent runtime): the action's own prompt is sent
            as the opening line into the same chat component — no separate
            session implementation for actions. When the gateway is
            unreachable, the chat component itself states that plainly (a
            four-way relay-error split); this no longer hardcodes an
            "unconnected" placeholder.
          */}
          {active && active.runtime === "hermes" && (
            <div className="oc-act-card">
              <strong style={{ color: "var(--ink)" }}>{active.label}</strong>
              <span className="text-xs" style={{ color: "var(--muted)" }}>
                {active.when}
              </span>
              <AgentChat flow={active} context={{ view, selection }} />
              <span className="text-[11px]" style={{ color: "var(--muted)" }}>
                出口:{active.commits.join(" / ")}(落盘仍回确认门)
              </span>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

/**
 * Capturing a thought — zero friction is a hard requirement, or capture
 * dies. No title, no slug, no confirmation dialog, no category picker: hit
 * Cmd/Ctrl+Enter and walk away. The number of fields on this surface is its
 * friction, and friction decides whether it gets used.
 */
function CaptureCanvas({
  view,
  selection,
  seed,
  onSeedConsumed,
}: {
  view: NavKey;
  selection?: string;
  /** The sentence carried over from promotion, used only to prefill — a
  person can edit or delete it, since it is a draft, not a fact. */
  seed?: string;
  onSeedConsumed?: () => void;
}) {
  const [body, setBody] = useState(seed ?? "");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<NoteCaptureResult | null>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const toast = useToast();

  useEffect(() => {
    area.current?.focus();
    // cursor lands at the end: prefill exists to save retyping, not to
    // require a click before continuing to type
    const end = area.current?.value.length ?? 0;
    area.current?.setSelectionRange(end, end);
  }, []);

  // the seed is stripped from the URL as soon as it enters the input — a
  // one-time handoff that would resurrect on the next open if left in place
  useEffect(() => {
    if (seed) onSeedConsumed?.();
  }, [seed, onSeedConsumed]);

  const submit = useCallback(async () => {
    const text = body.trim();
    if (!text || busy) return;
    setBusy(true);
    try {
      const result = await captureNote({
        note_kind: "fleeting",
        body: text,
        // free provenance: the current view and selection — three weeks later
        // you still know what you were looking at
        context: { view, selection },
      });
      setDone(result);
      setBody("");
      toast({ message: "已接住 —— 归档交给 notebook-manager", tone: "ok" });
    } catch (error) {
      const detail =
        error instanceof ApiError ? (error.detail as string) || error.message : String(error);
      // a hidden failure is the worst kind: if the write fails, say so —
      // never pretend it was accepted
      toast({ message: `没写进去:${detail}`, tone: "crit" });
    } finally {
      setBusy(false);
    }
  }, [body, busy, selection, toast, view]);

  return (
    <div className="oc-act-card">
      <div className="flex items-baseline justify-between gap-3">
        <strong style={{ color: "var(--ink)" }}>记录杂思</strong>
        <span className="text-[11px]" style={{ color: "var(--muted)" }}>
          落 notebook/inbox · 只新建、不覆写
        </span>
      </div>

      <textarea
        ref={area}
        className="oc-act-input"
        rows={8}
        value={body}
        placeholder="冒出来的想法、一句判断、一条根因…… 先接住,以后再整理。"
        onChange={(e) => setBody(e.target.value)}
        onKeyDown={(e) => {
          if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
            e.preventDefault();
            void submit();
          }
        }}
      />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px]" style={{ color: "var(--muted)" }}>
          自动带上「{view}
          {selection ? ` · ${selection}` : ""}」作为出处
        </span>
        <button
          type="button"
          className="oc-btn action-primary"
          disabled={!body.trim() || busy}
          onClick={() => void submit()}
        >
          {busy ? <Loader2 size={13} aria-hidden className="animate-spin" /> : null}
          {busy ? "写入中…" : "接住(⌘/Ctrl+Enter)"}
        </button>
      </div>

      {done && (
        <div className="grid gap-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <span>已落盘。正文归属已转移到私域 —— cockpit 只留一个引用:</span>
          {/* notebook:// is judged non-navigable, offering copy instead —
          honesty over pretending it can be opened. */}
          <RefLink refItem={{ label: done.relpath, href: done.ref }} />
        </div>
      )}
    </div>
  );
}
