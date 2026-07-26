import { useState } from "react";
import { Chip, DomainHeading, EmptyNotice } from "./DomainBits";
import { RefLink } from "./RefLink";
import { StockExpander } from "./StockExpander";
import { SEVERITY_COLOR } from "../severity";
import type { ProjectCard as ProjectCardData, ProjectGroup } from "../types";

/**
 * 项目域(§7):默认只渲染 `attention != null` 的卡;其余进"全部项目(N)→"。
 * `running/blocked/ready` 是库存,**只在单卡下钻里出现**,不进导航、不进默认列表。
 */
export function ProjectDomain({ groups }: { groups: ProjectGroup[] }) {
  const all = groups.flatMap((g) => g.projects);
  const needAttention = all.filter((p) => p.attention);
  const rest = all.filter((p) => !p.attention);

  return (
    <section className="grid gap-3">
      <DomainHeading title="项目" hint="默认只显示需要你的;其余进展开" />

      {needAttention.length === 0 ? (
        <EmptyNotice text="无需关注项" />
      ) : (
        <div className="grid max-w-[980px] gap-2.5 md:grid-cols-2">
          {needAttention.map((p) => (
            <ProjectTile key={p.slug} project={p} />
          ))}
        </div>
      )}

      <StockExpander label="全部项目" count={rest.length}>
        <div className="grid gap-2.5 md:grid-cols-2">
          {rest.map((p) => (
            <ProjectTile key={p.slug} project={p} />
          ))}
        </div>
      </StockExpander>
    </section>
  );
}

function ProjectTile({ project }: { project: ProjectCardData }) {
  const [drilled, setDrilled] = useState(false);
  const tone = project.attention ? SEVERITY_COLOR[project.attention.severity] : null;

  return (
    <article
      className="min-h-[132px] rounded-[10px] border p-[13px]"
      style={{ borderColor: "var(--line)", background: "var(--panel2)" }}
    >
      <h2 className="mt-1.5 mb-1 text-[15px]" style={{ color: "var(--ink)" }}>
        {project.title}
      </h2>

      {project.attention && tone ? (
        <p className="m-0" style={{ color: tone.fg }}>
          {project.attention.note}
        </p>
      ) : (
        <p className="m-0" style={{ color: "var(--muted)" }}>
          无需你处理
        </p>
      )}

      <div className="mt-2.5 flex flex-wrap gap-1.5 text-xs" style={{ color: "var(--muted)" }}>
        <Chip>{project.category}</Chip>
        <Chip>{project.substrate}</Chip>
        <Chip>
          <span className="mono">{project.slug}</span>
        </Chip>
      </div>

      <button
        type="button"
        aria-expanded={drilled}
        onClick={() => setDrilled((v) => !v)}
        className="mt-2.5 text-xs underline-offset-2 hover:underline"
        style={{ color: "var(--ink-dim)" }}
      >
        {drilled ? "收起下钻" : "下钻"}
      </button>

      {drilled && (
        <div className="mt-2 flex flex-wrap items-center gap-3 text-xs" style={{ color: "var(--muted)" }}>
          <span className="mono">
            running {project.running} · blocked {project.blocked} · ready {project.ready}
          </span>
          {project.memory_ref && <RefLink refItem={project.memory_ref} />}
        </div>
      )}
    </article>
  );
}

