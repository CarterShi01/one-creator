import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, FileQuestion } from "lucide-react";
import { readProjectIntentNode } from "../../api";
import { useResourceBody } from "../../useResourceBody";
import { EmptyState } from "../States";
import type { ProjectIntentEdge, ProjectIntentGraph, ProjectIntentNode } from "../../types";
import { useParam } from "../../url";
import { NavigationTree, type NavigationTreeItem } from "../../ui";

/**
 * A project's internal normative graph (ADR 0109): what it is trying to
 * approach, which boundaries are inviolable, which judgements are still only
 * premises, and which decisions have taken effect.
 *
 * This surface did not exist before. Project Intent has been a first-class
 * domain with its own protocol, manager, storage catalog entry and MCP tools,
 * while the cockpit had no field for it anywhere in the contract chain — so a
 * project's own direction was the one thing you could not see from the project
 * page. The gap was structural, not cosmetic.
 *
 * What earns the most ink here is an **unsettled assumption**. An intent that
 * has been accepted is settled; a premise still marked `unknown` or already
 * `refuted` is the thing that decides whether the work above it is built on
 * sand, and it is the reason to open this tab at all.
 */

const KIND_LABEL: Record<ProjectIntentNode["kind"], string> = {
  intent: "意图",
  constraint: "约束",
  assumption: "假设",
  decision: "决定",
  evidence: "证据",
};

const STATE_LABEL: Record<ProjectIntentNode["state"], string> = {
  proposed: "提议中",
  accepted: "已采纳",
  rejected: "已否决",
  superseded: "已取代",
  archived: "已归档",
};

const TRUTH_LABEL: Record<NonNullable<ProjectIntentNode["truth"]>, string> = {
  unknown: "未验证",
  supported: "有证据支持",
  refuted: "已被推翻",
};

/** Which relations hang off a node as inline chips rather than tree children.
 `refined_by` is the tree edge itself, so it is deliberately absent. */
const INLINE_RELATIONS: { relation: ProjectIntentEdge["relation"]; label: string }[] = [
  { relation: "constrained_by", label: "受约束于" },
  { relation: "supported_by", label: "证据支持" },
  { relation: "conflicts_with", label: "冲突于" },
  { relation: "supersedes", label: "取代" },
];

/** An assumption nobody has settled is the single most decision-worthy state
 on this page; a refuted one is worse — something above it is now unsound. */
function unsettled(node: ProjectIntentNode): boolean {
  return node.kind === "assumption" && (node.truth === "unknown" || node.truth === "refuted");
}

export function IntentTab({ graph, slug }: { graph?: ProjectIntentGraph | null; slug: string }) {
  const [intent, setIntent] = useParam("intent", { replace: false });
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(graph?.nodes.map((node) => node.ref) ?? []));
  const initial = graph?.nodes.some((node) => node.ref === intent) ? intent : undefined;
  const { active, body, error, loading, open, reset } = useResourceBody(readProjectIntentNode, initial);
  const openNode = (ref: string) => { setIntent(ref); void open(ref); };

  const byRef = useMemo(
    () => new Map((graph?.nodes ?? []).map((node) => [node.ref, node])),
    [graph],
  );
  const missingIntent = Boolean(intent && !byRef.has(intent));
  useEffect(() => { if (!intent) reset(); }, [intent, reset]);
  useEffect(() => { setExpanded(new Set(graph?.nodes.map((node) => node.ref) ?? [])); }, [graph]);

  /** Children along the tree edge, in declared display order. */
  const children = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const edge of graph?.edges ?? []) {
      if (edge.relation !== "refined_by") continue;
      if (!map.has(edge.source)) map.set(edge.source, []);
      map.get(edge.source)!.push(edge.target);
    }
    for (const list of map.values()) {
      list.sort((a, b) => (byRef.get(a)?.ordinal ?? 0) - (byRef.get(b)?.ordinal ?? 0));
    }
    return map;
  }, [graph, byRef]);

  const inline = useMemo(() => {
    const map = new Map<string, ProjectIntentEdge[]>();
    for (const edge of graph?.edges ?? []) {
      if (edge.relation === "refined_by") continue;
      if (!map.has(edge.source)) map.set(edge.source, []);
      map.get(edge.source)!.push(edge);
    }
    return map;
  }, [graph]);

  /**
   * Roots to render from. The authority already computes `root_intents`
   * (accepted intents nothing refines), and that is the intended entry point.
   * Falling back to "every node no edge points at" matters for a graph that is
   * still all proposals — otherwise a project mid-drafting would render blank
   * while genuinely having content, which reads as "nothing here" and is a lie.
   */
  const roots = useMemo(() => {
    if (!graph) return [];
    if (graph.root_intents.length > 0) return graph.root_intents.filter((ref) => byRef.has(ref));
    const targeted = new Set(
      graph.edges.filter((edge) => edge.relation === "refined_by").map((edge) => edge.target),
    );
    return graph.nodes.filter((node) => !targeted.has(node.ref)).map((node) => node.ref);
  }, [graph, byRef]);

  const openCount = useMemo(
    () => (graph?.nodes ?? []).filter(unsettled).length,
    [graph],
  );
  const treeItems = roots.map((ref) => intentTreeItem(ref, byRef, children, inline, openNode, new Set()))
    .filter((item): item is NavigationTreeItem => item !== null);

  // null means the graph could not be read — an unreachable authority, an
  // unbound store, or a project out of scope. It is emphatically not "this
  // project has no intent", and must never be rendered as an empty state.
  if (graph == null) {
    return (
      <EmptyState
        title="Project Intent 源不可达"
        hint="读不到这个项目的意图图，不等于它没有意图。可能是 Project Intent 存储端口未绑定，或权威暂时不可达。"
      />
    );
  }

  if (graph.nodes.length === 0) {
    return (
      <EmptyState
        title="这个项目还没有意图节点"
        hint={`权威已确认 ${slug} 的意图图为空。意图、约束、假设、决定与证据都还没有写下来。`}
      />
    );
  }

  return (
    <div className="grid gap-3">
      {graph.errors.length > 0 && (
        <div className="oc-surface grid gap-1.5 px-3 py-2.5" style={{ borderColor: "var(--crit)" }}>
          <span className="oc-eyebrow" style={{ color: "var(--crit)" }}>图自检失败</span>
          {graph.errors.map((message) => (
            <p key={message} className="m-0 text-xs" style={{ color: "var(--crit)" }}>{message}</p>
          ))}
        </div>
      )}

      <div className="oc-statstrip">
        <Stat label="节点" value={graph.nodes.length} />
        <Stat label="根意图" value={roots.length} />
        <Stat label="待裁决前提" value={openCount} tone={openCount > 0} />
      </div>

      <div className="oc-notebook">
        <div className="oc-notebook-index">
          <NavigationTree items={treeItems} selectedId={active ?? undefined} expandedIds={expanded}
            onExpandedChange={(keys) => setExpanded(new Set([...keys].map(String)))}
            ariaLabel="项目意图树" keyboardNavigationBehavior="tab" />
        </div>
        <div className="oc-notebook-body">
          {!active && (
            missingIntent ? <div className="grid gap-2">
              <p className="oc-empty"><AlertTriangle size={18} aria-hidden />这个意图节点不存在或当前身份不可见。</p>
              <button type="button" className="oc-btn w-fit" onClick={() => setIntent("")}>清除失效定位</button>
            </div> : <p className="oc-empty">
                <FileQuestion size={18} aria-hidden />
                选择一个节点查看正文。列表接口只带索引，正文按需读取。
              </p>
          )}
          {loading && <p>读取中…</p>}
          {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
          {body !== null && (
            body.trim()
              ? <pre className="oc-notebook-text">{body}</pre>
              : <p className="oc-empty">这个节点只有标题，没有正文。</p>
          )}
        </div>
      </div>
    </div>
  );
}

function intentTreeItem(
  ref_: string,
  byRef: Map<string, ProjectIntentNode>,
  children_: Map<string, string[]>,
  inline: Map<string, ProjectIntentEdge[]>,
  onOpen: (ref: string) => void,
  seen: Set<string>,
): NavigationTreeItem | null {
  const node = byRef.get(ref_);
  // a cycle must not hang the renderer. The authority already rejects cycles on
  // `refined_by`, and reports any it finds in `errors` — this is the second
  // line, so a bad graph degrades into a truncated tree rather than a frozen tab
  if (!node || seen.has(ref_) || seen.size > 12) return null;
  const nextSeen = new Set(seen).add(ref_);
  const kids = children_.get(ref_) ?? [];
  const chips = inline.get(ref_) ?? [];
  const warn = unsettled(node);
  return {
    id: ref_,
    label: node.title,
    icon: warn ? <AlertTriangle size={13} style={{ color: "var(--warn)" }} /> : undefined,
    meta: `${KIND_LABEL[node.kind]} · ${STATE_LABEL[node.state]}${node.truth ? ` · ${TRUTH_LABEL[node.truth]}` : ""}`,
    onAction: () => onOpen(ref_),
    description: chips.length > 0 ? <div className="flex flex-wrap gap-1">
          {INLINE_RELATIONS.map(({ relation, label }) => {
            const targets = chips.filter((edge) => edge.relation === relation);
            if (targets.length === 0) return null;
            return (
              <span key={relation} className="inline-flex flex-wrap items-baseline gap-1">
                <span>{label}</span>
                {targets.map((edge) => (
                  <button
                    key={edge.target}
                    type="button"
                    className="oc-chip"
                    onClick={(event) => {
                      event.stopPropagation();
                      onOpen(edge.target);
                    }}
                    title={edge.target}
                  >
                    {byRef.get(edge.target)?.title ?? edge.target}
                  </button>
                ))}
              </span>
            );
          })}
        </div> : undefined,
    children: kids.map((child) => intentTreeItem(child, byRef, children_, inline, onOpen, nextSeen))
      .filter((item): item is NavigationTreeItem => item !== null),
  };
}

function Stat({ label, value, tone }: { label: string; value: number; tone?: boolean }) {
  return (
    <div>
      <span className="oc-eyebrow">{label}</span>
      <strong className="mono" style={{ color: tone ? "var(--warn)" : "var(--ink)" }}>{value}</strong>
    </div>
  );
}
