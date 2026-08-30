import { useMemo, useState } from "react";
import { Facets, HandTag, KindTag, ReuseBar, SeverityDot } from "./bits";
import { matchResource, matchRole, tally } from "./util";
import { Highlight } from "../Highlight";
import { SortableTh } from "../SortableTh";
import { EmptyState } from "../States";
import { ApiError, decideTeamDraft } from "../../api";
import { useSort, type SortAccessors } from "../../table";
import { useParam } from "../../url";
import type { TeamHealthItem, TeamResource, TeamResourceDraft, TeamRole } from "../../types";
import type { Selection } from "./TeamPortalView";
import { RouteLink } from "../RouteLink";
import { RefLink } from "../RefLink";

/** Column accessors are hoisted to module scope — they're constants, and
 defining them inside a component would create a new object every render,
 dragging down a memo hook depending on them. */
const ROLE_SORT: SortAccessors<TeamRole> = {
  name: (r) => r.name,
  division: (r) => r.division,
  hand: (r) => r.hand,
  resources: (r) => r.resource_count,
};

const RESOURCE_SORT: SortAccessors<TeamResource> = {
  name: (r) => r.name,
  kind: (r) => r.kind,
  consumers: (r) => r.consumers.length,
};

/**
 * The roster lens: who do I have. A table grouped by division, not an
 * organization tree — a tree of dozens of roles in a narrow main area
 * would only be harder to scan, and a manager's real question is "who can
 * do this."
 */
export function RosterLens({
  roster,
  query,
  selected,
  onSelect,
}: {
  roster: TeamRole[];
  query: string;
  selected: Selection;
  onSelect: (s: Selection) => void;
}) {
  const [divisionRaw, setDivisionRaw] = useParam("division");
  const division = divisionRaw || null;
  const [hand, setHand] = useState<string | null>(null);

  const rows = useMemo(
    () =>
      roster
        .filter((r) => matchRole(r, query))
        .filter((r) => !division || r.division === division)
        .filter((r) => !hand || r.hand === hand)
        .sort((a, b) => a.division.localeCompare(b.division) || b.resource_count - a.resource_count),
    [roster, query, division, hand],
  );

  // when no header has been clicked, sorted equals rows — preserving the
  // informative default order above
  const { sorted, state, toggle } = useSort(rows, ROLE_SORT, "sortRoster");

  const maxRes = Math.max(1, ...roster.map((r) => r.resource_count));

  return (
    <div className="grid gap-3">
      <div className="grid gap-1.5">
        <Facets
          label="部门"
          options={tally(roster, (r) => r.division)}
          value={division}
          onChange={(value) => setDivisionRaw(value ?? "")}
        />
        <Facets label="手" options={tally(roster, (r) => r.hand)} value={hand} onChange={setHand} />
      </div>

      <Counted n={rows.length} total={roster.length} unit="角色" />

      <table className="oc-table">
        <thead>
          <tr>
            <SortableTh label="角色" sortKey="name" state={state} onToggle={toggle} />
            <SortableTh label="部门" sortKey="division" state={state} onToggle={toggle} />
            <SortableTh label="手" sortKey="hand" state={state} onToggle={toggle} />
            <SortableTh label="装备" sortKey="resources" state={state} onToggle={toggle} className="w-[120px]" />
            <th scope="col">职责</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr
              key={r.name}
              tabIndex={0}
              aria-selected={selected?.kind === "role" && selected.name === r.name}
              onClick={() => onSelect({ kind: "role", name: r.name })}
              onKeyDown={(e) => e.key === "Enter" && onSelect({ kind: "role", name: r.name })}
            >
              <td className="mono whitespace-nowrap" style={{ color: "var(--ink)" }}>
                {r.is_orchestrator && (
                  <span title="编排器:能拆卡派活" style={{ color: "var(--accent)" }}>
                    ◆{" "}
                  </span>
                )}
                <Highlight text={r.name} query={query} />
              </td>
              <td style={{ color: "var(--muted)" }}>
                <Highlight text={r.division} query={query} />
              </td>
              <td>
                <HandTag hand={r.hand} />
              </td>
              <td>
                <ReuseBar n={r.resource_count} max={maxRes} />
              </td>
              <td style={{ color: "var(--ink-dim)" }}>
                {/* truncation must pair with a tooltip — unable to see the
                    full text with nowhere else to see it means the column
                    might as well not exist. */}
                <span className="oc-clamp" title={r.does}>
                  <Highlight text={r.does} query={query} />
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <Empty />}
    </div>
  );
}

/**
 * The catalog lens: what capability do I have. Resources are first-class,
 * a resource-centric mental model. The consumers field is a reverse
 * dependency — zero consumers means orphaned, and that column is itself a
 * governance signal.
 */
export function CatalogLens({
  resources,
  query,
  selected,
  onSelect,
}: {
  resources: TeamResource[];
  query: string;
  selected: Selection;
  onSelect: (s: Selection) => void;
}) {
  const [kind, setKind] = useState<string | null>(null);
  const [onlyOrphan, setOnlyOrphan] = useState(false);

  const rows = useMemo(
    () =>
      resources
        .filter((r) => matchResource(r, query))
        .filter((r) => !kind || r.kind === kind)
        .filter((r) => !onlyOrphan || r.orphan)
        .sort((a, b) => b.consumers.length - a.consumers.length || a.name.localeCompare(b.name)),
    [resources, query, kind, onlyOrphan],
  );

  const { sorted, state, toggle } = useSort(rows, RESOURCE_SORT, "sortCatalog");

  const maxUse = Math.max(1, ...resources.map((r) => r.consumers.length));
  const orphans = resources.filter((r) => r.orphan).length;

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <Facets label="类别" options={tally(resources, (r) => r.kind)} value={kind} onChange={setKind} />
        {orphans > 0 && (
          <button type="button" className="oc-chip" aria-pressed={onlyOrphan} onClick={() => setOnlyOrphan((v) => !v)}>
            只看孤儿 <span className="mono ml-1 opacity-60">{orphans}</span>
          </button>
        )}
      </div>

      <Counted n={rows.length} total={resources.length} unit="资源" />

      <table className="oc-table">
        <thead>
          <tr>
            <SortableTh label="资源" sortKey="name" state={state} onToggle={toggle} />
            <SortableTh label="类别" sortKey="kind" state={state} onToggle={toggle} className="w-[86px]" />
            <SortableTh
              label="被谁在用"
              sortKey="consumers"
              state={state}
              onToggle={toggle}
              className="w-[120px]"
              title="按复用数排序 —— 升序就是把孤儿顶上来"
            />
            <th scope="col">做什么</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr
              key={`${r.kind}:${r.name}`}
              tabIndex={0}
              aria-selected={selected?.kind === "resource" && selected.name === r.name}
              onClick={() => onSelect({ kind: "resource", name: r.name })}
              onKeyDown={(e) => e.key === "Enter" && onSelect({ kind: "resource", name: r.name })}
            >
              <td className="mono" style={{ color: r.orphan ? "var(--warn)" : "var(--ink)" }}>
                <Highlight text={r.name} query={query} />
              </td>
              <td>
                <KindTag kind={r.kind} />
              </td>
              <td>
                <ReuseBar n={r.consumers.length} max={maxUse} />
              </td>
              <td style={{ color: "var(--ink-dim)" }}>
                <span className="oc-clamp" title={r.does || "未写描述"}>
                  {r.does ? (
                    <Highlight text={r.does} query={query} />
                  ) : (
                    <span style={{ color: "var(--warn)" }}>无描述</span>
                  )}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <Empty />}
    </div>
  );
}

/**
 * The health lens, the team channel's sole source of exceptions. Every
 * finding carries what to do about it, never a bare count — a number with
 * no clear next action is just another monitoring wall.
 */
export function HealthLens({ health, onSelect }: { health: TeamHealthItem[]; onSelect: (s: Selection) => void }) {
  if (health.length === 0) {
    return (
      <EmptyState
        tone="good"
        title="体检无异常"
        hint="没有孤儿资源,也没有描述太薄的角色"
      />
    );
  }

  return (
    <div className="grid gap-2">
      {health.map((h) => (
        <button
          key={`${h.kind}:${h.name}`}
          type="button"
          onClick={() => onSelect({ kind: h.kind === "orphan" ? "resource" : "role", name: h.name })}
          className="oc-surface flex items-start gap-2.5 px-3 py-2.5 text-left"
        >
          <span className="mt-1.5">
            <SeverityDot severity={h.severity} />
          </span>
          <span className="min-w-0">
            <span className="mono block" style={{ color: "var(--ink)" }}>
              {h.name}
            </span>
            <span className="block text-xs" style={{ color: "var(--muted)" }}>
              {h.detail}
            </span>
          </span>
        </button>
      ))}
    </div>
  );
}

export function DraftsLens({ drafts }: { drafts: TeamResourceDraft[] }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const decide = async (draft: TeamResourceDraft, decision: "approve" | "dismiss") => {
    setBusy(`${decision}:${draft.draft_id}`);
    setMessage(null);
    try {
      await decideTeamDraft(draft.draft_id, decision);
      setMessage(decision === "approve" ? "已批准；进入 Team 声明仍需 PR/apply。" : "已驳回。");
      window.setTimeout(() => window.location.reload(), 450);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : String(error));
    } finally {
      setBusy(null);
    }
  };

  if (drafts.length === 0) {
    return <EmptyState tone="good" title="没有待审学习项" hint="/learn 产生的 Team draft 会先来到这里；批准后仍需 PR/apply。" />;
  }

  return (
    <div className="grid gap-2.5">
      {message && <div className="oc-surface px-3 py-2 text-xs" style={{ color: "var(--muted)" }}>{message}</div>}
      {drafts.map((d) => (
        <article key={d.draft_id} className="oc-surface grid gap-2.5 px-3 py-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <KindTag kind={d.kind} />
                <span className="mono text-xs" style={{ color: "var(--muted)" }}>{d.source || "draft"}</span>
                {d.role && <RouteLink className="oc-chip" route={{
                  v: "map", kind: "team", obj: `role:${d.role}`,
                }} title="查看候选项关联角色">{d.role} →</RouteLink>}
                {d.project && <RouteLink className="oc-chip" route={{
                  v: "map", kind: "projects", obj: `project:${d.project}`,
                }} title="查看候选项来源项目">{d.project} →</RouteLink>}
              </div>
              <h3 className="mt-1 text-sm font-semibold" style={{ color: "var(--ink)" }}>{d.title}</h3>
            </div>
            <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{d.draft_id}</span>
          </div>

          {d.reason && <p className="text-xs leading-5" style={{ color: "var(--ink-dim)" }}>{d.reason}</p>}
          {d.effect && <p className="text-xs leading-5" style={{ color: "var(--muted)" }}>影响: {d.effect}</p>}

          {d.targets.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {d.targets.map((t, i) => t.object_ref
                ? <RefLink key={`${d.draft_id}:target:${i}`} refItem={{ label: t.object_ref, href: t.object_ref }} />
                : <span key={`${d.draft_id}:target:${i}`} className="oc-chip mono">{t.path || t.layer}</span>)}
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="oc-btn"
              disabled={busy !== null || d.kind === "team_suggestion"}
              title={d.kind === "team_suggestion" ? "治理建议需要先展开成具体 draft" : "批准后立即写入 team 真相源"}
              onClick={() => void decide(d, "approve")}
            >
              {busy === `approve:${d.draft_id}` ? "晋级中…" : "批准晋级"}
            </button>
            <button
              type="button"
              className="oc-btn"
              disabled={busy !== null}
              onClick={() => void decide(d, "dismiss")}
            >
              {busy === `dismiss:${d.draft_id}` ? "处理中…" : "驳回"}
            </button>
          </div>
        </article>
      ))}
    </div>
  );
}

function Counted({ n, total, unit }: { n: number; total: number; unit: string }) {
  return (
    <small style={{ color: "var(--muted)" }}>
      {n === total ? `${total} ${unit}` : `${n} / ${total} ${unit}`}
    </small>
  );
}

function Empty() {
  return <EmptyState title="没有匹配的条目" hint="试试清掉上方的面筛选,或把搜索词改短一点" />;
}
