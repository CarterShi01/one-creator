import type { RouteSnapshot } from "@frontend/frontend-core";
import type { ReactNode } from "react";
import type { TeamResource, TeamRole } from "@oc/contract/cockpit";
import type { SpacePage } from "@oc/contract/experience";
import { F2ObjectWorkspace } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { currentPatch, sourceState } from "./team-shared";

function Facts({ items }: { readonly items: readonly [string, string | number][] }) {
  return <dl className="oc-m8-object-facts">{items.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
}

function RelationGroup({ title, empty, children }: { readonly title: string; readonly empty: string; readonly children: ReactNode }) {
  return <section className="oc-m8-object-relations"><h2>{title}</h2><div>{children || <p>{empty}</p>}</div></section>;
}

function ObjectHeader({ type, title, id, description, tags, gap }: { readonly type: string; readonly title: string; readonly id: string; readonly description: string | undefined; readonly tags: readonly string[]; readonly gap?: string }) {
  return <header className="oc-m8-object-header"><span>{type}</span><h2>{title}</h2><code>{id}</code><div className="oc-m8-routing-description"><span>ROUTING DESCRIPTION · 路由说明</span><p>{description || "对象尚未声明用于路由的 description。"}</p></div><div>{tags.map((tag) => <small key={tag}>{tag}</small>)}</div><aside data-gap={gap ? "attention" : "clear"}><strong>{gap ? "需要处理" : "当前 Gap"}</strong><p>{gap ?? "当前没有已知缺口"}</p></aside></header>;
}

function RoleObject({ page, role, onNavigate }: { readonly page: SpacePage; readonly role: TeamRole; readonly onNavigate: (href: string) => void }) {
  const project = role.project ? page.projects.flatMap((group) => group.projects).find((item) => item.slug === role.project) : undefined;
  const health = page.team.portal?.health.filter((item) => item.name === role.name) ?? [];
  return <><ObjectHeader type="ROLE" title={role.name} id={role.name} description={role.does} tags={[role.division, role.hand, ...(role.is_orchestrator ? ["编排器"] : [])]} {...(health[0]?.detail ? { gap: health[0].detail } : {})} /><section className="oc-m8-object-section"><h2>身份与责任边界</h2><Facts items={[["Division", role.division], ["执行 Hand", role.hand], ["作用范围", project?.title ?? role.project ?? "全局"], ["编排能力", role.is_orchestrator ? "有" : "无"], ["能力装备", role.resource_count]]} /><div className="oc-m8-object-actions"><button type="button" onClick={() => onNavigate(`/cockpit?v=agent&agent_view=connections&agent=hand:${encodeURIComponent(role.hand)}`)}>在 Agent 中查看 →</button>{project ? <button type="button" onClick={() => onNavigate(`/cockpit?v=projects&obj=project:${encodeURIComponent(project.slug)}`)}>打开所属项目 →</button> : null}</div></section>{role.resources.map((group) => <RelationGroup key={group.kind} title={`${group.kind} · ${group.names.length}`} empty="没有绑定"><>{group.names.map((name) => <button type="button" key={name} onClick={() => onNavigate(currentPatch({ obj: `team-resource:${name}` }))}>{name}<span>打开资源 →</span></button>)}</></RelationGroup>)}{health.length > 1 ? <section className="oc-m8-object-section"><h2>全部体检发现</h2>{health.map((item) => <p key={`${item.kind}:${item.detail}`} data-severity={item.severity}>{item.kind} · {item.detail}</p>)}</section> : null}</>;
}

function ResourceObject({ page, resource, onNavigate }: { readonly page: SpacePage; readonly resource: TeamResource; readonly onNavigate: (href: string) => void }) {
  const health = page.team.portal?.health.filter((item) => item.name === resource.name) ?? [];
  const backends = page.infra.flatMap((group) => group.items).filter((item) => item.impacted_capabilities.includes(resource.name));
  const gap = resource.orphan ? "没有任何 Role 使用这项资源。" : health[0]?.detail;
  return <><ObjectHeader type="TEAM RESOURCE" title={resource.name} id={`${resource.kind}:${resource.name}`} description={resource.does} tags={[resource.kind, resource.source ?? "自建", resource.division ?? "共享"]} {...(gap ? { gap } : {})} /><section className="oc-m8-object-section"><h2>资源身份</h2><Facts items={[["类型", resource.kind], ["来源", resource.source ?? "自建"], ["Division", resource.division ?? "共享"], ["消费者", resource.consumers.length]]} />{resource.inherited.length ? <p className="oc-m8-inheritance-note">组级继承来源：{resource.inherited.join(" · ")}</p> : null}</section><RelationGroup title={`使用它的 Role · ${resource.consumers.length}`} empty="没有消费者"><>{resource.consumers.map((name) => <button type="button" key={name} onClick={() => onNavigate(currentPatch({ obj: `role:${name}` }))}>{name}<span>打开 Role →</span></button>)}</></RelationGroup><RelationGroup title={`基础设施后端 · ${backends.length}`} empty="没有声明支撑后端"><>{backends.map((item) => <button type="button" key={item.ref} onClick={() => onNavigate(`/cockpit?v=onboarding&system=infra&obj=infra:${encodeURIComponent(item.name)}`)}>{item.title ?? item.name}<span>{item.health} · {item.layer} →</span></button>)}</></RelationGroup>{health.length ? <section className="oc-m8-object-section"><h2>结构体检</h2>{health.map((item) => <p key={`${item.kind}:${item.detail}`} data-severity={item.severity}>{item.kind} · {item.detail}</p>)}</section> : null}</>;
}

/** One Team Role or resource. */
export function TeamObject({ page, route, onNavigate }: { readonly page: SpacePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const raw = route.params.obj ?? "";
  const [kind, ...rest] = raw.split(":");
  const id = rest.join(":");
  const portal = page.team.portal;
  const role = kind === "role" ? portal?.roster.find((item) => item.name === id) : undefined;
  const resource = kind === "team-resource" ? portal?.resources.find((item) => item.name === id) : undefined;
  if (!role && !resource) return <section className="oc-m8-state" role="alert"><h1>对象不存在或不可见</h1><p>当前 Team 门户没有这个对象。</p><button type="button" onClick={() => onNavigate("/cockpit?v=team")}>返回 Role 目录</button></section>;
  const title = role?.name ?? resource!.name;
  const gapCount = portal?.health.filter((item) => item.name === title).length ?? 0;
  const identityType = role ? "Role" : "Resource";
  const identityMeta = role ? role.division : `${resource!.kind} · ${resource!.consumers.length} consumers`;
  const primary = role ? <RoleObject page={page} role={role} onNavigate={onNavigate} /> : <ResourceObject page={page} resource={resource!} onNavigate={onNavigate} />;
  const detail = <aside className="oc-m8-node-detail"><h2>声明事实</h2><p>详情页展示 Team 门户已经 resolve 的业务对象，不从 UI 猜测关系。</p><dl><div><dt>对象引用</dt><dd><code>{raw}</code></dd></div><div><dt>声明来源</dt><dd>{role ? "Team profiles" : resource!.source ?? "Team catalog"}</dd></div><div><dt>关系数量</dt><dd>{role ? role.resource_count : resource!.consumers.length}</dd></div><div><dt>体检发现</dt><dd>{gapCount}</dd></div></dl></aside>;
  return <F2ObjectWorkspace label="团队对象" state={sourceState(page)} route={{ canonicalHref: currentPatch({}), restorationKey: "team-object-title", parent: { href: currentPatch({ obj: null }), label: "返回 Role 目录", restorationKey: `team-object:${raw}` } }} onNavigate={onNavigate} identity={<IdentityBand eyebrow={`Team / ${identityType}`} title={title} meta={<span>{identityMeta}</span>} />} primary={<article className="oc-m8-team-object" id="team-object-title" tabIndex={-1}>{primary}</article>} detail={detail} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Object", value: raw }, { label: "Truth", value: "resolved Team declarations" }, { label: "Health", value: `${gapCount} findings` }]} />} />;
}
