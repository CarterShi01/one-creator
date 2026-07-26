import { useMemo } from "react";
import { CatalogLens, HealthLens, RosterLens } from "./lenses";
import { MatrixLens } from "./MatrixLens";
import { DetailDrawer } from "./DetailDrawer";
import { useParam, useParamBatch } from "../../url";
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
 * 门户只读;真相仍在 `team/core/roster.yaml` + `resources.yaml`,前端零绑定逻辑。
 */

export type Selection = { kind: "role" | "resource"; name: string } | null;

type LensKey = "roster" | "catalog" | "matrix" | "health";

export function TeamPortalView({ portal, onNote }: { portal: TeamPortal; onNote?: (title: string) => void }) {
  /**
   * 透镜 / 搜索词 / 选中项全在 URL 里(P1-6)。
   * 选中项用 push 而不是 replace:**后退键应该关掉抽屉** —— 这是人在任何网页上
   * 对后退键的默认期待;而改搜索词用 replace,否则打八个字要按八次后退才退得出去。
   */
  const [lensRaw] = useParam("lens", { defaultValue: "roster" });
  const [query, setQuery] = useParam("q");
  const [selRaw, setSelRaw] = useParam("sel", { replace: false });
  const patch = useParamBatch();

  const lens = ((): LensKey =>
    lensRaw === "catalog" || lensRaw === "matrix" || lensRaw === "health" ? lensRaw : "roster")();

  // sel 形如 `role:codex` / `resource:kanban_mcp`
  const selection: Selection = useMemo(() => {
    const [kind, ...rest] = selRaw.split(":");
    const name = rest.join(":");
    if ((kind !== "role" && kind !== "resource") || !name) return null;
    return { kind, name };
  }, [selRaw]);

  const setSelection = (s: Selection) => setSelRaw(s ? `${s.kind}:${s.name}` : "");

  const LENSES: { key: LensKey; label: string; hint: string; badge?: number }[] = [
    { key: "roster", label: "花名册", hint: "我有谁" },
    { key: "catalog", label: "资源目录", hint: "我有什么本事" },
    { key: "matrix", label: "复用矩阵", hint: "谁在用什么" },
    { key: "health", label: "体检", hint: "该收拾什么", badge: portal.health.length },
  ];

  return (
    <div className={selection ? "oc-portal has-drawer" : "oc-portal"}>
      <div className="min-w-0">
        <div className="oc-lensbar">
          <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="团队镜头">
            {LENSES.map((l) => (
              <button
                key={l.key}
                type="button"
                role="tab"
                aria-selected={lens === l.key}
                // 换透镜时一并清掉选中项与排序:它们属于上一个透镜,带过去只会让人看到一屏怪状态
                onClick={() => patch({ lens: l.key === "roster" ? null : l.key, sel: null, sortRoster: null, sortCatalog: null })}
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
            <RosterLens roster={portal.roster} query={query} selected={selection} onSelect={setSelection} />
          )}
          {lens === "catalog" && (
            <CatalogLens resources={portal.resources} query={query} selected={selection} onSelect={setSelection} />
          )}
          {lens === "matrix" && <MatrixLens portal={portal} query={query} onSelect={setSelection} />}
          {lens === "health" && <HealthLens health={portal.health} onSelect={setSelection} />}
        </div>
      </div>

      <DetailDrawer
        portal={portal}
        selection={selection}
        onSelect={setSelection}
        onClose={() => setSelection(null)}
        onNote={onNote}
      />    </div>
  );
}
