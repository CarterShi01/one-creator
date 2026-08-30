import { ChevronDown, ChevronRight, Search, ShieldCheck, Wrench } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useMemo, useState } from "react";
import type { McpRoleMap, McpRoleSurface, RoleMapMember, RoleMapRole } from "../../../contract/role-map";
import { patchCurrentParams, useParam } from "../url";
import { RouteLink } from "./RouteLink";
import { sourceOwnerRoute } from "../source-route";

function allRoles(roots: RoleMapRole[]): RoleMapRole[] {
  return roots.flatMap((role) => [role, ...allRoles(role.roles)]);
}

function roleMatches(role: RoleMapRole, query: string): boolean {
  if (!query) return true;
  const text = [
    role.ref,
    role.name,
    role.description,
    role.instructions,
    ...role.uses,
    ...role.skills.flatMap((member) => [member.ref, member.name, member.description]),
    ...role.tools.flatMap((member) => [member.ref, member.name, member.description]),
  ].join("\n").toLocaleLowerCase();
  return text.includes(query);
}

function branchMatches(role: RoleMapRole, query: string): boolean {
  return roleMatches(role, query) || role.roles.some((child) => branchMatches(child, query));
}

export function RoleMapDomain({ value }: { value: McpRoleMap }) {
  const [surfaceRaw] = useParam("role_surface", { defaultValue: "architecture", replace: false });
  const surfaceId: McpRoleSurface["id"] = surfaceRaw === "runtime" ? "runtime" : "architecture";
  const surface = value.surfaces.find((item) => item.id === surfaceId) ?? value.surfaces[0];
  const [selectedRef, setSelectedRef] = useParam("role_ref", { replace: false });
  const [query, setQuery] = useState("");
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(surface?.roots.map((role) => role.ref)));
  const roles = useMemo(() => allRoles(surface?.roots ?? []), [surface]);
  const selected = selectedRef ? roles.find((role) => role.ref === selectedRef) : roles[0];
  const normalizedQuery = query.trim().toLocaleLowerCase();

  useEffect(() => {
    setExpanded(new Set(surface?.roots.map((role) => role.ref) ?? []));
    setQuery("");
  }, [surface]);

  if (!surface || roles.length === 0) {
    return <p className="m-0 text-sm" style={{ color: "var(--muted)" }}>图谱中没有可展示的 Role。</p>;
  }

  return (
    <div className="grid gap-4">
      <SurfaceHeader value={value} active={surface} onChange={(id) => patchCurrentParams({
        role_surface: id, role_ref: null,
      }, false)} />
      <div className="grid min-h-[620px] gap-3 lg:grid-cols-[minmax(280px,0.37fr)_minmax(0,0.63fr)]">
        <aside className="flex min-h-0 flex-col overflow-hidden rounded-xl border"
          style={{ borderColor: "var(--line)", background: "var(--panel)" }} aria-label={`${surface.label} Role 树`}>
          <div className="border-b p-3" style={{ borderColor: "var(--line)" }}>
            <label className="flex items-center gap-2 rounded-lg border px-3 py-2"
              style={{ borderColor: "var(--line2)", background: "var(--panel2)" }}>
              <Search size={14} aria-hidden style={{ color: "var(--muted)" }} />
              <span className="sr-only">搜索 Role、Skill 或 Tool</span>
              <input value={query} onChange={(event) => setQuery(event.target.value)}
                className="min-w-0 flex-1 border-0 bg-transparent p-0 text-xs outline-none"
                style={{ color: "var(--ink)" }} placeholder="搜索 Role、Skill、Tool…" />
            </label>
          </div>
          <div className="min-h-0 flex-1 overflow-auto p-2">
            {surface.roots.some((role) => branchMatches(role, normalizedQuery)) ? surface.roots.map((role) => (
              <RoleTreeNode key={role.ref} role={role} depth={0} query={normalizedQuery}
                selectedRef={selected?.ref ?? selectedRef} expanded={expanded}
                onSelect={setSelectedRef}
                onToggle={(ref) => setExpanded((current) => {
                  const next = new Set(current);
                  if (next.has(ref)) next.delete(ref); else next.add(ref);
                  return next;
                })} />
            )) : (
              <p className="m-0 p-4 text-center text-xs" style={{ color: "var(--muted)" }}>没有匹配结果</p>
            )}
          </div>
        </aside>
        {selected
          ? <RoleDetail value={value} surface={surface} role={selected} onSelect={setSelectedRef} />
          : <div className="rounded-xl border p-5" role="status"
              style={{ borderColor: "var(--warn)", background: "var(--panel)" }}>
              <h2 className="m-0 text-base">Role 节点不存在或当前身份不可见</h2>
              <p className="mono mt-2 break-all text-xs" style={{ color: "var(--muted)" }}>{selectedRef}</p>
              <button type="button" className="oc-btn mt-3" onClick={() => setSelectedRef("")}>清除失效定位</button>
            </div>}
      </div>
    </div>
  );
}

function SurfaceHeader({ value, active, onChange }: {
  value: McpRoleMap;
  active: McpRoleSurface;
  onChange: (id: McpRoleSurface["id"]) => void;
}) {
  return (
    <div className="rounded-xl border p-3" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="oc-segment" role="tablist" aria-label="MCP 命令面">
          {value.surfaces.map((surface) => (
            <button key={surface.id} type="button" role="tab" aria-selected={surface.id === active.id}
              aria-pressed={surface.id === active.id} onClick={() => onChange(surface.id)}>
              {surface.label}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span className="oc-tag mono">{active.endpoint}</span>
          <span className="oc-tag" style={{ color: active.execution === "runtime" ? "var(--ok)" : "var(--accent)" }}>
            {active.execution === "runtime" ? "可运行" : "只披露，不执行"}
          </span>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs" style={{ color: "var(--muted)" }}>
        <span><strong style={{ color: "var(--ink)" }}>{active.counts.role}</strong> Role</span>
        <span><strong style={{ color: "var(--ink)" }}>{active.counts.skill}</strong> Skill</span>
        <span><strong style={{ color: "var(--ink)" }}>{active.counts.tool}</strong> Tool</span>
        <span>入口：<span className="mono">{active.gateway_tools.join(" · ")}</span></span>
        <span>命令：<span className="mono">{active.prompts.join(" · ")}</span></span>
      </div>
    </div>
  );
}

function RoleTreeNode({ role, depth, query, selectedRef, expanded, onSelect, onToggle }: {
  role: RoleMapRole;
  depth: number;
  query: string;
  selectedRef: string;
  expanded: Set<string>;
  onSelect: (ref: string) => void;
  onToggle: (ref: string) => void;
}) {
  if (!branchMatches(role, query)) return null;
  const hasChildren = role.roles.length > 0;
  const open = Boolean(query) || expanded.has(role.ref);
  return (
    <div>
      <div className="flex items-stretch gap-0.5" style={{ paddingLeft: depth * 14 }}>
        <button type="button" onClick={() => hasChildren && onToggle(role.ref)} disabled={!hasChildren}
          className="grid w-7 shrink-0 place-items-center rounded-md border-0 bg-transparent p-0"
          aria-label={hasChildren ? `${open ? "折叠" : "展开"} ${role.name}` : undefined}>
          {hasChildren ? (open ? <ChevronDown size={13} /> : <ChevronRight size={13} />) : <span className="h-1 w-1 rounded-full" style={{ background: "var(--line2)" }} />}
        </button>
        <button type="button" onClick={() => onSelect(role.ref)}
          className="min-w-0 flex-1 rounded-lg border px-2.5 py-2 text-left"
          style={{
            borderColor: selectedRef === role.ref ? "var(--accent-dim)" : "transparent",
            background: selectedRef === role.ref ? "var(--accent-ghost)" : "transparent",
          }}>
          <span className="block truncate text-xs font-medium" style={{ color: "var(--ink)" }}>{role.name}</span>
          <span className="mono block truncate text-[10px]" style={{ color: "var(--muted)" }}>{role.ref}</span>
        </button>
      </div>
      {hasChildren && open && role.roles.map((child) => (
        <RoleTreeNode key={child.ref} role={child} depth={depth + 1} query={query}
          selectedRef={selectedRef} expanded={expanded} onSelect={onSelect} onToggle={onToggle} />
      ))}
    </div>
  );
}

function RoleDetail({ value, surface, role, onSelect }: {
  value: McpRoleMap;
  surface: McpRoleSurface;
  role: RoleMapRole;
  onSelect: (ref: string) => void;
}) {
  return (
    <article className="min-w-0 overflow-auto rounded-xl border p-4 sm:p-5"
      style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="mono m-0 break-all text-[11px]" style={{ color: "var(--accent)" }}>{role.ref}</p>
          <h2 className="m-0 mt-1 text-xl font-semibold" style={{ color: "var(--ink)" }}>{role.name}</h2>
        </div>
        <span className="oc-tag">{role.roles.length} 子 Role · {role.skills.length} Skill · {role.tools.length} Tool</span>
      </div>

      <DetailSection title="职责">
        <p className="m-0 text-sm leading-6" style={{ color: "var(--ink-dim)" }}>{role.description || "未声明职责。"}</p>
      </DetailSection>

      <DetailSection title="边界与说明">
        <p className="m-0 whitespace-pre-wrap text-xs leading-5" style={{ color: "var(--muted)" }}>{role.instructions || "未声明额外边界。"}</p>
      </DetailSection>

      {role.uses.length > 0 && <DetailSection title="依赖 / Uses">
        <div className="flex flex-wrap gap-1.5">{role.uses.map((ref) => {
          const owner = value.surfaces.find((candidate) => allRoles(candidate.roots).some((item) => item.ref === ref));
          return owner ? <RouteLink key={ref} className="oc-tag mono" route={{
            v: "onboarding", system: "map", role_surface: owner.id, role_ref: ref,
          }} title="打开依赖 Role">{ref} →</RouteLink> : <span key={ref} className="oc-tag mono">{ref}</span>;
        })}</div>
      </DetailSection>}

      {role.sources.length > 0 && <DetailSection title="事实来源">
        <div className="grid gap-2 sm:grid-cols-2">{role.sources.map((source) => (
          <div key={`${source.key}:${source.source}`} className="rounded-lg border p-3" style={{ borderColor: "var(--line)", background: "var(--panel2)" }}>
            <p className="mono m-0 text-[11px]" style={{ color: "var(--accent)" }}>{source.key}</p>
            <p className="m-0 mt-1 break-words text-xs" style={{ color: "var(--ink-dim)" }}>{source.source}</p>
            <p className="m-0 mt-2 text-[10px]" style={{ color: "var(--muted)" }}>{source.owner} · {source.classification}</p>
            {sourceOwnerRoute(source.key) && <RouteLink route={sourceOwnerRoute(source.key)!}
              className="mt-2 inline-flex text-[10px]" title="查看这项事实所属模块">查看所属模块 →</RouteLink>}
          </div>
        ))}</div>
      </DetailSection>}

      {role.roles.length > 0 && <DetailSection title="子 Role">
        <div className="grid gap-2 sm:grid-cols-2">{role.roles.map((child) => (
          <button key={child.ref} type="button" onClick={() => onSelect(child.ref)}
            className="rounded-lg border p-3 text-left" style={{ borderColor: "var(--line)", background: "var(--panel2)" }}>
            <span className="block text-xs font-medium" style={{ color: "var(--ink)" }}>{child.name}</span>
            <span className="mono mt-1 block text-[10px]" style={{ color: "var(--muted)" }}>{child.ref}</span>
            <span className="mt-2 line-clamp-2 block text-[11px] leading-4" style={{ color: "var(--ink-dim)" }}>{child.description}</span>
          </button>
        ))}</div>
      </DetailSection>}

      {role.skills.length > 0 && <DetailSection title="Skills">
        <MemberList members={role.skills} surface={surface} />
      </DetailSection>}

      {role.tools.length > 0 && <DetailSection title="Tools">
        <MemberList members={role.tools} surface={surface} />
      </DetailSection>}
    </article>
  );
}

function DetailSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-6">
      <h3 className="m-0 mb-2 text-xs font-semibold uppercase tracking-[0.08em]" style={{ color: "var(--muted)" }}>{title}</h3>
      {children}
    </section>
  );
}

function MemberList({ members, surface }: { members: RoleMapMember[]; surface: McpRoleSurface }) {
  return <div className="grid gap-2">{members.map((member) => (
    <div key={member.ref} className="rounded-lg border p-3" style={{ borderColor: "var(--line)", background: "var(--panel2)" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          {member.kind === "tool" ? <Wrench size={13} aria-hidden style={{ color: "var(--accent)" }} /> : <ShieldCheck size={13} aria-hidden style={{ color: "var(--ok)" }} />}
          <span className="text-xs font-medium" style={{ color: "var(--ink)" }}>{member.name}</span>
          <span className="mono text-[10px]" style={{ color: "var(--muted)" }}>{member.ref}</span>
        </div>
        {member.kind === "tool" && <span className="oc-tag">
          {surface.execution === "disclosure-only" ? "结构事实" : member.read_only ? "只读" : "可写"}
        </span>}
      </div>
      {member.description && <p className="m-0 mt-2 text-[11px] leading-4" style={{ color: "var(--ink-dim)" }}>{member.description}</p>}
      <RouteLink route={{ v: "map", kind: "team", q: member.name }}
        className="mt-2 inline-flex text-[10px]" title="在团队资源中筛选同名声明">在团队资源中筛选 →</RouteLink>
      {member.uses.length > 0 && <p className="mono m-0 mt-2 break-words text-[10px]" style={{ color: "var(--muted)" }}>uses: {member.uses.join(" · ")}</p>}
      {member.sources && member.sources.length > 0 && <div className="mt-2 flex flex-wrap gap-1.5">
        {member.sources.map((source) => (
          <span key={`${member.ref}:${source.key}`} className="oc-tag" title={source.source}>
            {source.key} · {source.owner}
          </span>
        ))}
      </div>}
    </div>
  ))}</div>;
}
