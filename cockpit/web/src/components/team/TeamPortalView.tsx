import { BuildLens, ReviewLens, RunLens } from "./lenses";
import { TeamCapabilityGraph } from "./TeamCapabilityGraph";
import { useParam, useParamBatch } from "../../url";
import { useRoleMapQuery } from "../../query/experience";
import type { ResourceObjectRef } from "../../resource-object";
import type { TeamPortal } from "../../types";
import { PageTabs, PageToolbar, SearchField } from "../../ui";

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
        <PageTabs items={LENSES} selectedKey={lens} onSelectionChange={(next) => patch({
          lens: next === "panorama" ? null : next,
          division: null,
          sortRoster: null,
          sortCatalog: null,
          team_node: null,
          team_layer: null,
        })} ariaLabel="团队镜头">
          {lens === "panorama" && <PageToolbar label="团队搜索" trailing={<SearchField
            value={query}
            onChange={setQuery}
            placeholder="搜索 Role / Skill / Tool…"
            label="搜索团队"
          />} />}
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
        </PageTabs>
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
