import { useMemo } from "react";
import { Plus } from "lucide-react";
import { DomainHeading, Stat } from "./DomainBits";
import { Highlight } from "./Highlight";
import { RefLink } from "./RefLink";
import { EmptyState } from "./States";
import { SEVERITY_COLOR } from "../severity";
import { useParam, useParamBatch } from "../url";
import { PROJECT_CATEGORY_LABEL, type ResourceObjectRef } from "../resource-object";
import type { ProjectCard as ProjectCardData, ProjectGroup, ProjectInstance } from "../types";

/**
 * 项目域 —— ADR-0065 的问句:**我正在用能力干什么?**
 *
 * **原来那版丢了什么**:
 *
 * 1. **维度一个都没露面。** 声明层(`project/core/<slug>.yaml`)给了四个维度 ——
 *    category(os/venture/knowledge/growth/ops/lab)· division(职能)· exposure(私/公,单向门)
 *    · substrate(t0/t1/t2 可达性)。旧实现把 `groups` 直接 flatMap 打平,
 *    连后端已经分好的 category 分组都渲染没了,页面上只剩一堆等价的卡。
 * 2. **description 整条没显示。** 它是声明层里**唯一的路由面**——"什么样的活派到这里"。
 *    没有它,项目卡就只剩标题,既回答不了频道的问句,也回答不了"这件事该派给谁"。
 * 3. **裁决 A 没落地。** "正在跑的 cron / 正在干活的手 / 某条 workflow"属于**项目**
 *    (基础设施只回答"我有没有 cron 这项能力")。旧卡片里只有看板三个计数,
 *    于是 cron、workflow 这些带功能倾向的东西在座舱里无处可归。
 */

/** 闭集 category 的人读名。传英文 key 就翻,传中文就原样 —— 两种快照都吃得下。 */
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
  // 领域是**归属** —— 没声明就是没声明,不猜、不拿 category 充数。
  // "未归属"自成一组本身就是一张 gap 卡:这些项目吃的是谁的配额?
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
}: {
  groups: ProjectGroup[];
  shared?: boolean;
  onOpenObject: (ref: ResourceObjectRef) => void;
  onCreate?: () => void;
}) {
  // 维度与搜索词进 URL:"按部门看项目"这种视图才能被收藏、被发出去
  // 默认 category:左栏按“这是什么项目”建立稳定目录;area 仍是战略归属镜头。
  const [dimRaw] = useParam("dim", { defaultValue: "category" });
  const dim = (DIMENSIONS.some((d) => d.key === dimRaw) ? dimRaw : "category") as Dimension;
  const [group] = useParam("group");
  const [query, setQuery] = useParam("q");
  const patch = useParamBatch();

  const all = useMemo(() => groups.flatMap((g) => g.projects), [groups]);

  // 分组键 → 领域标题(后端已按领域分组,label 就是领域名)。
  // 前端不再写一份领域中文名 —— 那就是第二份真相,改 areas.yaml 时必漂。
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
    // 组内把"需要你"的排前面;组间按项目数降序 —— 大头先看见
    return [...m.entries()]
      .map(([key, projects]) => ({
        key,
        projects: [...projects].sort((a, b) => Number(!!b.attention) - Number(!!a.attention)),
      }))
      .sort((a, b) => b.projects.length - a.projects.length);
  }, [rows, dim, areaLabel, groups, shared]);

  const stats = useMemo(() => {
    const instances = all.flatMap((p) => p.instances ?? []);
    // ★ null = 不知道,不是 0。聚合只能加**已知**的,并把“有几个项目不知道”说出来 ——
    // 把 null 当 0 加进去,就把“看板没接线”渲染成了“一切都很安静”。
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

  return (
    <section className="grid gap-3.5">
      <DomainHeading
        title="项目"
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
              <div key={p.slug} className="oc-surface flex items-center gap-2.5 px-3 py-2.5">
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
              </div>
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
  // ★ null = 看板未接线(不知道)；0 = 确实没卡。两者必须分开渲染。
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

      {/* 路由面:项目卡的正文。没有它,这张卡就只是一个标题 */}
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
        {project.division && <Tag>{project.division}</Tag>}
        <Tag mono>{SUBSTRATE_LABEL[project.substrate] ?? project.substrate}</Tag>
        {project.exposure === "public" && (
          <span className="oc-tag" style={{ borderColor: "var(--warn)", color: "var(--warn)" }} title="ADR-0066 单向门:已出境的内容收不回来">
            公开
          </span>
        )}
      </div>

      {/* 裁决 A:实例归项目 */}
      {(instances.length > 0 || !cardsKnown || (cards ?? 0) > 0) && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t pt-2 text-[11px]" style={{ borderColor: "var(--line)" }}>
          {!cardsKnown && (
            <span className="mono" style={{ color: "var(--muted)" }} title="该项目的看板不在快照里 —— 不知道,不是没有">
              卡 —
            </span>
          )}
          {cardsKnown && (cards ?? 0) > 0 && (
            <span className="mono" style={{ color: "var(--muted)" }} title="看板卡:在跑 / 阻塞 / 待办">
              卡 {project.running} 跑 · {project.blocked} 阻 · {project.ready} 待
            </span>
          )}
          {instances.map((i) => (
            <span key={`${i.kind}:${i.name}`} className="inline-flex items-center gap-1.5" title={i.detail}>
              <span
                className="block h-[6px] w-[6px] flex-none rounded-full"
                style={{ background: INSTANCE_TONE[i.state] }}
                aria-hidden
              />
              <span className="mono" style={{ color: i.state === "dead" ? "var(--crit)" : "var(--ink-dim)" }}>
                {i.name}
              </span>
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

