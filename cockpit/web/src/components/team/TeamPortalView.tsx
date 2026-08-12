import { CatalogLens, DraftsLens, HealthLens, RosterLens } from "./lenses";
import { MatrixLens } from "./MatrixLens";
import { useParam, useParamBatch } from "../../url";
import type { ResourceObjectRef } from "../../resource-object";
import type { TeamPortal } from "../../types";

/**
 * The team resource portal, this cockpit's implementation of an existing
 * design.
 *
 * That design originally lived as an eight-lens tab elsewhere; once the
 * cockpit took over the team channel, it moved here, but only the four
 * lenses that fit on one screen of bounded bandwidth: roster (who do I
 * have), catalog (what capability do I have), reuse matrix (who's using
 * what), health (what needs cleanup).
 *
 * The three lenses left behind, and why — a tradeoff, not an oversight:
 * lineage DAG and supply chain need a graph library, and this package is
 * deliberately dependency-free; calibration depends on a private-side
 * evaluation endpoint. That last reason is now outdated: once cross-domain
 * traffic moved to a tailnet tunnel, the public side can reach the private
 * side, so "never calls back to the private side" is no longer a blocker.
 * Calibration is simply not built yet, not impossible — building it means
 * adding a forwarding route through the tunnel on the panel side, never a
 * direct connection from the frontend.
 *
 * The mental model is unchanged: team means a resource manager. Resources
 * are first-class, roles are consumers. The portal is read-only; truth
 * still lives in the roster and capability catalog declarations, with zero
 * binding logic on the frontend.
 */

export type Selection = { kind: "role" | "resource"; name: string } | null;

type LensKey = "roster" | "catalog" | "matrix" | "health" | "drafts";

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
  const [lensRaw] = useParam("lens", { defaultValue: "roster" });
  const [query, setQuery] = useParam("q");
  const patch = useParamBatch();

  const lens = ((): LensKey =>
    lensRaw === "catalog" || lensRaw === "matrix" || lensRaw === "health" || lensRaw === "drafts"
      ? lensRaw
      : "roster")();

  const openSelection = (selection: Selection) => {
    if (!selection) return;
    onOpenObject({
      kind: selection.kind === "role" ? "role" : "team-resource",
      id: selection.name,
    });
  };

  const LENSES: { key: LensKey; label: string; hint: string; badge?: number }[] = [
    { key: "roster", label: "花名册", hint: "我有谁" },
	    { key: "catalog", label: "资源目录", hint: "我有什么本事" },
	    { key: "matrix", label: "复用矩阵", hint: "谁在用什么" },
	    { key: "drafts", label: "候选/晋级", hint: "待你批准的 team 资源变更", badge: portal.drafts?.length },
	    { key: "health", label: "体检", hint: "该收拾什么", badge: portal.health.length },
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
                  lens: l.key === "roster" ? null : l.key,
                  division: null,
                  sortRoster: null,
                  sortCatalog: null,
                })}
                className="oc-lens"
                title={l.hint}
              >
                {l.label}
                {l.badge ? <span className="oc-lens-badge mono">{l.badge}</span> : null}
              </button>
            ))}
          </div>

          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜角色 / 资源 / 职责…"
            aria-label="搜索团队"
            className="oc-search"
          />
        </div>

        <div className="mt-3.5">
          {lens === "roster" && (
            <RosterLens roster={portal.roster} query={query} selected={null} onSelect={openSelection} />
          )}
          {lens === "catalog" && (
            <CatalogLens resources={portal.resources} query={query} selected={null} onSelect={openSelection} />
          )}
	          {lens === "matrix" && <MatrixLens portal={portal} query={query} onSelect={openSelection} />}
	          {lens === "drafts" && <DraftsLens drafts={portal.drafts ?? []} />}
	          {lens === "health" && <HealthLens health={portal.health} onSelect={openSelection} />}
        </div>
      </div>
    </div>
  );
}
