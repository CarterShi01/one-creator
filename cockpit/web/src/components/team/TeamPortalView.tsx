import { CatalogLens, DraftsLens, HealthLens, RosterLens } from "./lenses";
import { MatrixLens } from "./MatrixLens";
import { useParam, useParamBatch } from "../../url";
import type { ResourceObjectRef } from "../../resource-object";
import type { TeamPortal } from "../../types";

/**
 * team 资源门户 —— one-creator `docs/design/team-portal-ui.md` 在座舱里的落地面。
 *
 * 那份设计原本挂在 hermes-webui 的 Team tab 上(8 镜头);座舱按 ADR-0065 接管团队频道后,
 * 它跟着搬过来,但**只搬能在带宽有界的一块屏上成立的四个镜头**:
 *
 *   L4 花名册(我有谁)· L1 目录(我有什么本事)· L2 复用矩阵(谁在用什么)· L6 体检(该收拾什么)
 *
 * 没搬的三个及原因(不是遗漏,是取舍):
 *   L3 血缘 DAG / L7 供应链 —— 要图库(cytoscape+dagre),而本仓库刻意零依赖;
 *   L8 校准 —— 依赖 `/api/team/eval` 这个私域端点。
 *     ⚠️ 原因已过期(ADR-0072):跨域主路改成 tailnet 隧道后,公网面**可以**触达私域了,
 *     "不回连私域"不再是拦路的理由。L8 现在是**还没做**,不是做不了 —— 要做就在
 *     `panel` 侧加一条经隧道的转发,别在前端直连。
 *
 * 心智不变:**team = 资源管理器**。资源是一等公民,角色是消费者。
 * 门户只读;真相仍在 `team/core/roster.yaml` + `capability/core/catalog.yaml`,前端零绑定逻辑。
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
  * 透镜 / 搜索词全在 URL 里(P1-6);对象选择统一交给 `obj=role:...`。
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
