import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { ReactNode } from "react";
import type { TeamResource, TeamRole } from "@oc/contract/cockpit";
import type { SpacePage } from "@oc/contract/experience";
import {
  catalogByRef,
  catalogChildren,
  catalogInstructions,
  type ContextureNodeCatalogV1,
  type ContextureNodeDescriptorV1,
  type McpRoleMap,
} from "@oc/contract/role-map";
import { F2ObjectWorkspace } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { DisclosurePath, ProcedureDocument, ToolInputContract } from "./capability-detail";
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
  return <><ObjectHeader type="ROLE" title={role.name} id={role.name} description={role.does} tags={[role.division, role.hand, ...(role.is_orchestrator ? ["编排器"] : [])]} {...(health[0]?.detail ? { gap: health[0].detail } : {})} /><section className="oc-m8-object-section"><h2>身份与责任边界</h2><Facts items={[["Division", role.division], ["执行 Hand", role.hand], ["作用范围", project?.title ?? role.project ?? "全局"], ["编排能力", role.is_orchestrator ? "有" : "无"], ["能力装备", role.resource_count]]} /><div className="oc-m8-object-actions"><button type="button" onClick={() => onNavigate(`/cockpit?v=workbench&workbench=center&runtime_resource=hand:${encodeURIComponent(role.hand)}`)}>在运行中心查看 Hand →</button>{project ? <button type="button" onClick={() => onNavigate(`/cockpit?v=map&kind=projects&obj=project:${encodeURIComponent(project.slug)}`)}>打开所属项目 →</button> : null}</div></section>{role.resources.map((group) => <RelationGroup key={group.kind} title={`${group.kind} · ${group.names.length}`} empty="没有绑定"><>{group.names.map((name) => <button type="button" key={name} onClick={() => onNavigate(currentPatch({ obj: `${group.kind === "skill" ? "skill" : "team-resource"}:${name}` }))}>{name}<span>{group.kind === "skill" ? "打开 Skill 流程 →" : "打开资源 →"}</span></button>)}</></RelationGroup>)}{health.length > 1 ? <section className="oc-m8-object-section"><h2>全部体检发现</h2>{health.map((item) => <p key={`${item.kind}:${item.detail}`} data-severity={item.severity}>{item.kind} · {item.detail}</p>)}</section> : null}</>;
}

function ResourceObject({ page, resource, onNavigate }: { readonly page: SpacePage; readonly resource: TeamResource; readonly onNavigate: (href: string) => void }) {
  const health = page.team.portal?.health.filter((item) => item.name === resource.name) ?? [];
  const backends = page.infra.flatMap((group) => group.items).filter((item) => item.impacted_capabilities.includes(resource.name));
  const gap = resource.orphan ? "没有任何 Role 使用这项资源。" : health[0]?.detail;
  return <><ObjectHeader type="TEAM RESOURCE" title={resource.name} id={`${resource.kind}:${resource.name}`} description={resource.does} tags={[resource.kind, resource.source ?? "自建", resource.division ?? "共享"]} {...(gap ? { gap } : {})} /><section className="oc-m8-object-section"><h2>资源身份</h2><Facts items={[["类型", resource.kind], ["来源", resource.source ?? "自建"], ["Division", resource.division ?? "共享"], ["消费者", resource.consumers.length]]} />{resource.inherited.length ? <p className="oc-m8-inheritance-note">组级继承来源：{resource.inherited.join(" · ")}</p> : null}</section><RelationGroup title={`使用它的 Role · ${resource.consumers.length}`} empty="没有消费者"><>{resource.consumers.map((name) => <button type="button" key={name} onClick={() => onNavigate(currentPatch({ obj: `role:${name}` }))}>{name}<span>打开 Role →</span></button>)}</></RelationGroup><RelationGroup title={`基础设施后端 · ${backends.length}`} empty="没有声明支撑后端"><>{backends.map((item) => <button type="button" key={item.ref} onClick={() => onNavigate(`/cockpit?v=onboarding&system=infra&obj=infra:${encodeURIComponent(item.name)}`)}>{item.title ?? item.name}<span>{item.health} · {item.layer} →</span></button>)}</></RelationGroup>{health.length ? <section className="oc-m8-object-section"><h2>结构体检</h2>{health.map((item) => <p key={`${item.kind}:${item.detail}`} data-severity={item.severity}>{item.kind} · {item.detail}</p>)}</section> : null}</>;
}

interface CapabilityInstance {
  readonly role: ContextureNodeDescriptorV1;
  readonly member: ContextureNodeDescriptorV1;
}

function allRoles(catalog: ContextureNodeCatalogV1, roles: readonly ContextureNodeDescriptorV1[]): ContextureNodeDescriptorV1[] {
  return roles.flatMap((role) => [role, ...allRoles(catalog, catalogChildren(catalog, role.ref, { kind: "role" }))]);
}

function capabilityInstances(roleMap: McpRoleMap, kind: "skill" | "tool", name: string): CapabilityInstance[] {
  const runtime = roleMap.surfaces.find((surface) => surface.id === "runtime");
  const catalog = runtime?.catalog;
  const team = catalog ? catalogByRef(catalog).get("team") : undefined;
  if (!catalog || !team) return [];
  return allRoles(catalog, catalogChildren(catalog, team.ref, { kind: "role" })).flatMap((role) => catalogChildren(catalog, role.ref, { kind })
    .filter((member) => member.name === name)
    .map((member) => ({ role, member })));
}

function CapabilityObject({ kind, name, instances, page, onNavigate }: { readonly kind: "skill" | "tool"; readonly name: string; readonly instances: readonly CapabilityInstance[]; readonly page: SpacePage; readonly onNavigate: (href: string) => void }) {
  const members = instances.map((instance) => instance.member);
  const description = members.find((member) => member.description)?.description;
  const instructions = members.map(catalogInstructions).find(Boolean) ?? "";
  const schema = members.find((member) => member.tool?.input_schema)?.tool?.input_schema;
  const uses = [...new Set(members.flatMap((member) => member.uses))];
  const refs = [...new Set(members.map((member) => member.ref))];
  const owners = [...new Map(instances.map((instance) => [instance.role.ref, instance.role])).values()];
  const resource = page.team.portal?.resources.find((item) => item.kind === kind && item.name === name);
  const health = page.team.portal?.health.filter((item) => item.name === name) ?? [];
  const readOnly = kind === "tool" && members.every((member) => member.tool?.read_only === true);
  return <>
    <ObjectHeader type={`CONTEXTURE ${kind.toUpperCase()}`} title={name} id={`${kind}:${name}`} description={description} tags={[kind === "skill" ? "模型执行" : "框架执行", ...(kind === "tool" ? [readOnly ? "只读" : "可能写入"] : []), `${owners.length} Roles`, `${refs.length} instances`]} {...(health[0]?.detail ? { gap: health[0].detail } : {})} />
    <DisclosurePath kind={kind} />
    {kind === "skill" ? <section className="oc-m8-capability-content" aria-labelledby="capability-procedure-title"><header><span>MODEL-EXECUTED METHOD</span><h2 id="capability-procedure-title">完整执行流程</h2><p>以下是 Contexture 在打开这个 Skill 时交给模型的完整 instructions，不是二次摘要。</p></header>{instructions ? <ProcedureDocument value={instructions} /> : <p className="oc-m8-capability-missing">Role Map 未携带流程正文；这不是一个完整的 Skill 披露。</p>}</section>
      : <section className="oc-m8-capability-content" aria-labelledby="capability-contract-title"><header><span>EXECUTABLE CONTRACT</span><h2 id="capability-contract-title">调用参数</h2><p>以下 schema 与 Contexture 校验实际调用时使用的 wire contract 相同。</p></header><ToolInputContract {...(schema ? { schema } : {})} /></section>}
    <RelationGroup title={`持有这个 ${kind === "skill" ? "Skill" : "Tool"} 的 Role · ${owners.length}`} empty="没有 Role 持有"><>{owners.map((role) => <button type="button" key={role.ref} onClick={() => onNavigate(currentPatch({ obj: `role:${role.name}` }))}>{role.name}<span>{role.description || role.ref}</span></button>)}</></RelationGroup>
    {uses.length ? <section className="oc-m8-object-section"><h2>Uses · 依赖能力</h2><div className="oc-m8-capability-code-list">{uses.map((ref) => <code key={ref}>{ref}</code>)}</div></section> : null}
    <section className="oc-m8-object-section"><h2>Contexture 实例地址 · {refs.length}</h2><div className="oc-m8-capability-code-list">{refs.map((ref) => <code key={ref}>{ref}</code>)}</div></section>
    {resource ? <section className="oc-m8-object-section"><h2>Team 目录投影</h2><Facts items={[["来源", resource.source ?? "自建"], ["Division", resource.division ?? "共享"], ["目录消费者", resource.consumers.length]]} /></section> : null}
  </>;
}

function CapabilityProvenance({ kind, name, instances }: { readonly kind: "skill" | "tool"; readonly name: string; readonly instances: readonly CapabilityInstance[] }) {
  const members = instances.map((instance) => instance.member);
  const refs = new Set(members.map((member) => member.ref));
  const owners = new Set(instances.map((instance) => instance.role.ref));
  return <aside className="oc-m8-node-detail oc-m8-capability-provenance"><span>CAPABILITY SEMANTICS</span><h2>{kind === "skill" ? "模型执行的方法" : "框架执行的工具"}</h2><p>{kind === "skill" ? "description 负责路由；instructions 是唯一、完整的执行流程。Skill 没有可调用函数。" : "description 负责路由；input_schema 定义可接受参数；read_only 告诉宿主这次调用是否会改变外部世界。"}</p><dl><div><dt>对象引用</dt><dd><code>{kind}:{name}</code></dd></div><div><dt>Role 数量</dt><dd>{owners.size}</dd></div><div><dt>编译实例</dt><dd>{refs.size}</dd></div><div><dt>执行者</dt><dd>{kind === "skill" ? "Model" : "Contexture"}</dd></div>{kind === "tool" ? <div><dt>副作用边界</dt><dd>{members.every((member) => member.tool?.read_only === true) ? "只读" : "可能写入"}</dd></div> : null}</dl></aside>;
}

export function TeamObject({ page, roleMap, route, onNavigate }: { readonly page: SpacePage; readonly roleMap?: McpRoleMap; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const raw = route.params.obj ?? "";
  const [kind, ...rest] = raw.split(":");
  const id = rest.join(":");
  const portal = page.team.portal;
  const role = kind === "role" ? portal?.roster.find((item) => item.name === id) : undefined;
  const resource = kind === "team-resource" ? portal?.resources.find((item) => item.name === id) : undefined;
  const capabilityKind = kind === "skill" || kind === "tool" ? kind : undefined;
  const instances = capabilityKind && roleMap ? capabilityInstances(roleMap, capabilityKind, id) : [];
  if (!role && !resource && !instances.length) return <section className="oc-m8-state" role="alert"><span>TEAM OBJECT</span><h1>对象不存在或不可见</h1><p>当前 Team 门户与 Runtime Role Map 都没有这个对象。</p><button type="button" onClick={() => onNavigate("/cockpit?v=map&kind=team")}>返回 Role 目录</button></section>;
  const title = role?.name ?? resource?.name ?? id;
  const gapCount = portal?.health.filter((item) => item.name === title).length ?? 0;
  const identityType = role ? "Role" : resource ? "Resource" : capabilityKind === "skill" ? "Skill" : "Tool";
  const identityMeta = role ? role.division : resource ? `${resource.kind} · ${resource.consumers.length} consumers` : `${instances.length} compiled instances`;
  const primary = role ? <RoleObject page={page} role={role} onNavigate={onNavigate} /> : resource ? <ResourceObject page={page} resource={resource} onNavigate={onNavigate} /> : <CapabilityObject kind={capabilityKind!} name={id} instances={instances} page={page} onNavigate={onNavigate} />;
  const detail = capabilityKind ? <CapabilityProvenance kind={capabilityKind} name={id} instances={instances} /> : <aside className="oc-m8-node-detail"><span>OBJECT PROVENANCE</span><h2>声明事实</h2><p>详情页展示 Team 门户已经 resolve 的业务对象，不从 UI 猜测关系。</p><dl><div><dt>对象引用</dt><dd><code>{raw}</code></dd></div><div><dt>声明来源</dt><dd>{role ? "Team profiles" : resource!.source ?? "Team catalog"}</dd></div><div><dt>关系数量</dt><dd>{role ? role.resource_count : resource!.consumers.length}</dd></div><div><dt>体检发现</dt><dd>{gapCount}</dd></div></dl></aside>;
  return <F2ObjectWorkspace label="团队对象" state={sourceState(page)} route={{ canonicalHref: currentPatch({}), restorationKey: "team-object-title", parent: { href: currentPatch({ obj: null }), label: "返回 Role 目录", restorationKey: `team-object:${raw}` } }} onNavigate={onNavigate} identity={<IdentityBand eyebrow={`Space · Team / ${identityType}`} title={title} meta={<span>{identityMeta}</span>} />} primary={<article className={`oc-m8-team-object${capabilityKind ? " oc-m8-capability-object" : ""}`} id="team-object-title" tabIndex={-1}>{primary}</article>} detail={detail} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Object", value: raw }, { label: "Truth", value: capabilityKind ? "compiled Contexture Role Map" : "resolved Team declarations" }, ...(roleMap && capabilityKind ? [{ label: "Digest", value: roleMap.content_digest }] : []), { label: "Health", value: `${gapCount} findings` }]} />} />;
}
