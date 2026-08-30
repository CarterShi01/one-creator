import { useMemo } from "react";
import { Plus } from "lucide-react";
import { DomainHeading, Stat } from "./DomainBits";
import { Highlight } from "./Highlight";
import { RefLink } from "./RefLink";
import { EmptyState } from "./States";
import { SourceStateNotice } from "./States";
import { SEVERITY_COLOR } from "../severity";
import { useParam, useParamBatch } from "../url";
import { PROJECT_CATEGORY_LABEL, type ResourceObjectRef } from "../resource-object";
import type { ProjectCard as ProjectCardData, ProjectGroup, ProjectInstance } from "../types";
import { RouteLink } from "./RouteLink";

/**
 * The project domain, answering "what am I doing with my capability right now."
 *
 * Three things an earlier version lost: none of the declaration layer's
 * four dimensions (category, division, exposure, substrate reachability)
 * surfaced at all — groups were flattened directly, losing even the
 * category grouping the backend had already computed, leaving a page of
 * otherwise-equivalent cards; the description field never rendered at all,
 * even though it is the declaration layer's sole routing surface — what
 * kind of work gets sent here — and without it a project card is only a
 * title, unable to answer either the channel's own question or "who should
 * this be routed to"; and an earlier ruling never landed — a running cron
 * job, a hand currently working, or a specific workflow all belong to the
 * project, not to infrastructure (which only answers "do I have the cron
 * capability at all"), yet the old card carried only three board counts,
 * leaving cron jobs and workflows with nowhere to live in the cockpit.
 */

/** Human-readable names for the category closed set. Translates an
 English key, passes a CJK value through unchanged — accepts either
 page shape. */
const SUBSTRATE_LABEL: Record<string, string> = {
  t0: "t0 裸目录",
  t1: "t1 本地 git",
  t2: "t2 远端可达",
};

const INSTANCE_LABEL: Record<ProjectInstance["kind"], string> = {
  cron: "cron",
  workflow: "workflow",
  hand: "手",
  card: "卡",
};

const INSTANCE_TONE: Record<ProjectInstance["state"], string> = {
  running: "var(--ok)",
  ready: "var(--accent)",
  blocked: "var(--warn)",
  dead: "var(--crit)",
};

type Dimension = "area" | "category" | "division" | "substrate" | "exposure";

const DIMENSIONS: { key: Dimension; label: string; hint: string }[] = [
  { key: "area", label: "按领域", hint: "它吃的是哪个域的注意力配额 —— **归属**,单值唯一(ADR 0076)" },
  { key: "category", label: "按性质", hint: "项目是什么:OS 本体 / 创业线 / 知识 / 实验…(属性,不是归属)" },
  { key: "division", label: "按职能", hint: "归哪个职能管(值域与 team 同一棵组织树)" },
  { key: "substrate", label: "按可达性", hint: "t0 裸目录 / t1 本地 git / t2 远端可达" },
  { key: "exposure", label: "按暴露面", hint: "声明出不出私域;public 是单向门" },
];

function label(
  project: ProjectCardData,
  dim: Dimension,
  areaLabel: Record<string, string>,
): string {
  // area is ownership — undeclared means undeclared, never guessed, never
  // filled in with category as a substitute. An "unowned" group existing
  // on its own is itself a gap card: whose budget are these projects
  // drawing from?
  if (dim === "area") {
    if (!project.area) return "⚠ 未归属领域";
    return areaLabel[project.area] ?? project.area;
  }
  if (dim === "category") return PROJECT_CATEGORY_LABEL[project.category] ?? project.category;
  if (dim === "division") return project.division ?? "未归属";
  if (dim === "substrate") return SUBSTRATE_LABEL[project.substrate] ?? project.substrate;
  return project.exposure === "public" ? "公开" : "私域";
}

export function ProjectDomain({
  groups,
  shared = false,
  onOpenObject,
  onCreate,
  source,
}: {
  groups: ProjectGroup[];
  shared?: boolean;
  onOpenObject: (ref: ResourceObjectRef) => void;
  onCreate?: () => void;
  source?: { ok: boolean; state?: string; detail?: string };
}) {
  // both the grouping dimension and the search term live in the URL, so a
  // view like "projects by division" can be bookmarked and shared.
  // category is the default — the left column builds a stable catalog by
  // "what kind of project is this"; area remains the strategic-ownership lens
  const [dimRaw] = useParam("dim", { defaultValue: "category" });
  const dim = (DIMENSIONS.some((d) => d.key === dimRaw) ? dimRaw : "category") as Dimension;
  const [group] = useParam("group");
  const [query, setQuery] = useParam("q");
  const patch = useParamBatch();

  const all = useMemo(() => groups.flatMap((g) => g.projects), [groups]);

  // the group key maps to an area title — the backend already groups by
  // area, so the label is simply the area name. The frontend keeps no
  // separate area name translation of its own, which would be a second
  // source of truth guaranteed to drift whenever the areas declaration changes
  const areaLabel = useMemo(
    () => Object.fromEntries(groups.map((g) => [g.key, g.label])) as Record<string, string>,
    [groups],
  );

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return all.filter(
      (p) =>
        (!group || (dim === "category" ? p.category === group : label(p, dim, areaLabel) === group)) &&
        (!q ||
          p.slug.toLowerCase().includes(q) ||
          p.title.toLowerCase().includes(q) ||
          (p.description ?? "").toLowerCase().includes(q) ||
          (p.division ?? "").toLowerCase().includes(q)),
    );
  }, [all, query, group, dim, areaLabel]);

  const sections = useMemo(() => {
    if (shared) return [{ key: groups[0]?.label ?? "共享项目", projects: rows }];
    const m = new Map<string, ProjectCardData[]>();
    for (const p of rows) {
      const key = label(p, dim, areaLabel);
      if (!m.has(key)) m.set(key, []);
      m.get(key)!.push(p);
    }
    // within a group, items needing attention rank first; between groups,
    // larger groups rank first, so the bulk is seen sooner
    return [...m.entries()]
      .map(([key, projects]) => ({
        key,
        projects: [...projects].sort((a, b) => Number(!!b.attention) - Number(!!a.attention)),
      }))
      .sort((a, b) => b.projects.length - a.projects.length);
  }, [rows, dim, areaLabel, groups, shared]);

  const stats = useMemo(() => {
    const instances = all.flatMap((p) => p.instances ?? []);
    // null means unknown, never zero. An aggregate can only sum known
    // values, and must state how many projects are unknown — treating null
    // as zero would render "the board isn't wired up" as "everything is quiet"
    const unknown = all.filter((p) => p.running == null).length;
    const sum = (pick: (p: ProjectCardData) => number | null) =>
      all.reduce((n, p) => n + (pick(p) ?? 0), 0);
    return {
      total: all.length,
      unknown,
      running: instances.filter((i) => i.state === "running").length + sum((p) => p.running),
      blocked: instances.filter((i) => i.state === "blocked" || i.state === "dead").length +
        sum((p) => p.blocked),
      attention: all.filter((p) => p.attention).length,
    };
  }, [all]);

  const alerts = all.filter((p) => p.attention);

  if (all.length === 0) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="项目" level={2} actions={!shared && onCreate ? (
          <button type="button" className="oc-btn action-primary" onClick={onCreate}>
            <Plus size={13} aria-hidden />新建项目
          </button>
        ) : undefined} />
        <SourceStateNotice source={source} noun="项目" emptyHint="创建第一个项目，把目标、工作与长期知识放到同一个上下文中。" />
      </section>
    );
  }

  return (
    <section className="grid gap-3.5">
      <DomainHeading
        title="项目"
        level={2}
        actions={!shared && onCreate ? (
          <button type="button" className="oc-btn action-primary" onClick={onCreate}>
            <Plus size={13} aria-hidden />
            新建项目
          </button>
        ) : undefined}
      />

      <div className="oc-statstrip">
        <Stat label="项目" value={stats.total} />
        <Stat
          label="在跑实例"
          value={stats.running}
          note={stats.unknown > 0
            ? `cron / workflow / 手 / 卡；${stats.unknown} 个项目看板未接线,未计入`
            : "cron / workflow / 手 / 卡"}
        />
        <Stat label="卡住" value={stats.blocked} tone={stats.blocked > 0} />
        <Stat label="需要你" value={stats.attention} tone={stats.attention > 0} />
      </div>

      {alerts.length > 0 && (
        <div className="grid gap-2" style={{ maxWidth: "var(--measure)" }}>
          <span className="oc-eyebrow">需要你处理</span>
          {alerts.map((p) => {
            const tone = SEVERITY_COLOR[p.attention!.severity];
            return (
              <RouteLink key={p.slug} route={{ v: "map", kind: "projects", obj: `project:${p.slug}` }}
                className="oc-surface flex items-center gap-2.5 px-3 py-2.5" title={`打开项目 ${p.title}`}>
                <span
                  className="block h-[7px] w-[7px] flex-none rounded-full"
                  style={{ background: tone.fg }}
                  aria-hidden
                />
                <span className="mono flex-none" style={{ color: "var(--ink)" }}>
                  {p.slug}
                </span>
                <span className="min-w-0 flex-1 truncate text-xs" style={{ color: "var(--muted)" }}>
                  {p.attention!.note}
                </span>
              </RouteLink>
            );
          })}
        </div>
      )}

      <div className="oc-lensbar">
        {!shared && <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="分组维度">
          {DIMENSIONS.map((d) => (
            <button
              key={d.key}
              type="button"
              role="tab"
              aria-selected={dim === d.key}
              onClick={() => patch({ dim: d.key === "category" ? null : d.key, group: null })}
              className="oc-lens"
              title={d.hint}
            >
              {d.label}
            </button>
          ))}
        </div>}
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="搜项目 / 路由面…"
          aria-label="搜索项目"
          className="oc-search"
        />
      </div>

      {sections.length === 0 ? (
        <EmptyState
          title="没有匹配的项目"
          hint={query ? `没有 slug / 标题 / 路由面包含“${query}”的项目` : undefined}
        />
      ) : (
        sections.map((s) => (
          <div key={s.key} className="grid gap-2">
            <div className="flex items-baseline gap-2">
              <h2 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>
                {s.key}
              </h2>
              <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>
                {s.projects.length}
              </span>
            </div>
            <div className="grid gap-2.5 xl:grid-cols-2" style={{ maxWidth: "var(--measure)" }}>
              {s.projects.map((p) => (
                <ProjectTile
                  key={p.slug}
                  project={p}
                  query={query}
                  onOpen={() => onOpenObject({ kind: "project", id: p.slug })}
                />
              ))}
            </div>
          </div>
        ))
      )}
    </section>
  );
}

function ProjectTile({ project, query, onOpen }: { project: ProjectCardData; query: string; onOpen: () => void }) {
  const tone = project.attention ? SEVERITY_COLOR[project.attention.severity] : null;
  const instances = project.instances ?? [];
  // null means the board isn't wired up (unknown); 0 means genuinely no
  // cards. The two must render distinctly
  const cardsKnown = project.running != null;
  const cards = cardsKnown
    ? (project.running ?? 0) + (project.blocked ?? 0) + (project.ready ?? 0)
    : null;

  return (
    <article
      className="grid gap-2 rounded-[10px] border p-3"
      style={{ borderColor: tone ? tone.fg : "var(--line)", background: "var(--panel2)" }}
    >
      <header className="flex items-baseline gap-2">
        <h3 className="m-0 text-[14px] font-semibold">
          <button
            type="button"
            onClick={onOpen}
            className="border-0 bg-transparent p-0 text-left font-inherit"
            style={{ color: "var(--ink)" }}
          >
            <Highlight text={project.title} query={query} />
          </button>
        </h3>
        <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>
          <Highlight text={project.slug} query={query} />
        </span>
      </header>

      {/* the routing surface: a project card's body. Without it, the card
          is only a title. */}
      {project.description ? (
        <p className="oc-clamp-4 m-0 text-xs" style={{ color: "var(--ink-dim)" }} title={project.description}>
          <Highlight text={project.description} query={query} />
        </p>
      ) : (
        <p className="m-0 text-xs" style={{ color: "var(--warn)" }}>
          声明里没有 description —— 派活时没有路由面可依据
        </p>
      )}

      {project.attention && tone && (
        <p className="m-0 text-xs" style={{ color: tone.fg }}>
          {project.attention.note}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-1.5">
        <Tag>{PROJECT_CATEGORY_LABEL[project.category] ?? project.category}</Tag>
        {project.division && <RouteLink className="oc-tag" title={`在团队中查看 ${project.division}`}
          route={{ v: "map", kind: "team", division: project.division }}>{project.division} →</RouteLink>}
        <Tag mono>{SUBSTRATE_LABEL[project.substrate] ?? project.substrate}</Tag>
        {project.exposure === "public" && (
          <span className="oc-tag" style={{ borderColor: "var(--warn)", color: "var(--warn)" }} title="ADR-0066 单向门:已出境的内容收不回来">
            公开
          </span>
        )}
      </div>

      {/* instances belong to the project */}
      {(instances.length > 0 || !cardsKnown || (cards ?? 0) > 0) && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t pt-2 text-[11px]" style={{ borderColor: "var(--line)" }}>
          {!cardsKnown && (
            <span className="mono" style={{ color: "var(--muted)" }} title="本次项目查询未返回看板状态 —— 不知道，不是没有">
              卡 —
            </span>
          )}
          {cardsKnown && (cards ?? 0) > 0 && (
            <RouteLink className="mono" route={{ v: "map", kind: "projects", obj: `project:${project.slug}`, ptab: "work" }}
              title="打开项目任务">
              卡 {project.running} 跑 · {project.blocked} 阻 · {project.ready} 待
            </RouteLink>
          )}
          {instances.map((i) => (
            <span key={`${i.kind}:${i.name}`} className="inline-flex items-center gap-1.5" title={i.detail}>
              <span
                className="block h-[6px] w-[6px] flex-none rounded-full"
                style={{ background: INSTANCE_TONE[i.state] }}
                aria-hidden
              />
              {i.ref
                ? <RefLink refItem={{ label: i.name, href: i.ref }} />
                : <span className="mono" style={{ color: i.state === "dead" ? "var(--crit)" : "var(--ink-dim)" }}>
                    {i.name}
                  </span>}
              <span style={{ color: "var(--muted)" }}>{INSTANCE_LABEL[i.kind]}</span>
            </span>
          ))}
        </div>
      )}

      {project.memory_ref && (
        <div className="text-[11px]">
          <RefLink refItem={project.memory_ref} />
        </div>
      )}
    </article>
  );
}

function Tag({ children, mono }: { children: React.ReactNode; mono?: boolean }) {
  return (
    <span className={`oc-tag${mono ? " mono" : ""}`} style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
      {children}
    </span>
  );
}
