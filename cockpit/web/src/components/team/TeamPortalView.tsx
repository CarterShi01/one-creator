import { BuildLens, ReviewLens, RunLens } from "./lenses";
import { TeamCapabilityGraph } from "./TeamCapabilityGraph";
import { useParam, useParamBatch } from "../../url";
import { useRoleMapQuery } from "../../query/experience";
import type { ResourceObjectRef } from "../../resource-object";
import type { TeamPortal } from "../../types";

/**
 * The team resource portal, this cockpit's implementation of an existing
 * design.
 *
 * The panorama answers what the Team is; Build, Review and Run are the three
 * operational moments around it. The graph remains the signature surface,
 * while the other lenses stay deliberately quiet and task-oriented.
 */

export type Selection = { kind: "role" | "resource"; name: string } | null;

type LensKey = "panorama" | "build" | "review" | "run";

export function TeamPortalView({
  portal,
  onOpenObject,
}: {
  portal: TeamPortal;
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  /**
   * The lens and search term both live in the URL; object selection is
   * unified under one param.
   */
  const [lensRaw] = useParam("lens", { defaultValue: "panorama" });
  const [query, setQuery] = useParam("q");
  const patch = useParamBatch();

  // Old shared links remain readable after the Team operations redesign.
  const lens: LensKey = lensRaw === "governance" || lensRaw === "drafts" || lensRaw === "health"
    ? "review"
    : lensRaw === "build" || lensRaw === "review" || lensRaw === "run"
      ? lensRaw
      : "panorama";
  const roleMap = useRoleMapQuery(lens === "panorama");

  const openSelection = (selection: Selection) => {
    if (!selection) return;
    onOpenObject({
      kind: selection.kind === "role" ? "role" : "team-resource",
      id: selection.name,
    });
  };

  const candidateCount = portal.ops?.stats.candidates ?? 0;
  const reviewCount = candidateCount + (portal.drafts?.length ?? 0) + portal.health.length;
  const routineCount = portal.ops?.stats.active_routines ?? 0;
  const LENSES: { key: LensKey; label: string; hint: string; badge?: number }[] = [
    { key: "panorama", label: "能力全景", hint: "Role、Skill、Tool 与复用关系" },
    { key: "build", label: "构建", hint: "导入证据并发起能力优化" },
    { key: "review", label: "审核", hint: "候选晋级与结构体检", badge: reviewCount },
    { key: "run", label: "运行", hint: "后台日程、Provider 与运行记录", badge: routineCount },
  ];

  return (
    <div className="oc-portal">
      <div className="min-w-0">
        <div className="oc-lensbar">
          <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="团队镜头">
            {LENSES.map((l) => (
              <button
                key={l.key}
                type="button"
                role="tab"
                aria-selected={lens === l.key}
                onClick={() => patch({
                  lens: l.key === "panorama" ? null : l.key,
                  division: null,
                  sortRoster: null,
                  sortCatalog: null,
                  team_node: null,
                  team_layer: null,
                })}
                className="oc-lens"
                title={l.hint}
              >
                {l.label}
                {l.badge ? <span className="oc-lens-badge mono">{l.badge}</span> : null}
              </button>
            ))}
          </div>

          {lens === "panorama" && <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="搜索 Role / Skill / Tool…"
              aria-label="搜索团队"
              className="oc-search"
            />}
        </div>

        <div className="mt-3.5">
          {lens === "panorama" && (
            roleMap.isPending ? <RoleMapState message="正在载入 Team 能力全景…" />
              : roleMap.isError ? <RoleMapState message={`Team 全景不可用：${roleMap.error.message}`} error />
                : <TeamCapabilityGraph value={roleMap.data} portal={portal} query={query}
                    onOpenObject={openSelection} />
          )}
          {lens === "build" && <BuildLens portal={portal} />}
          {lens === "review" && <ReviewLens portal={portal} onSelect={openSelection} />}
          {lens === "run" && <RunLens portal={portal} />}
        </div>
      </div>
    </div>
  );
}

function RoleMapState({ message, error = false }: { message: string; error?: boolean }) {
  return (
    <div className="rounded-xl border p-6 text-sm" role="status" style={{
      borderColor: error ? "var(--crit)" : "var(--line)",
      background: "var(--panel)",
      color: error ? "var(--crit)" : "var(--muted)",
    }}>{message}</div>
  );
}
