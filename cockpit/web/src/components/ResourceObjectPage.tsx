import { AlertTriangle, ArrowLeft, CheckCircle2 } from "lucide-react";
import type { ReactNode } from "react";
import type {
  AreaCard,
  GoalCard,
  InfraCapability,
  InfraCategory,
  MessageItem,
  ProjectCard,
  Ref,
  TeamResource,
  TeamRole,
} from "../types";
import type { ResourcePage } from "../../../contract/experience";
import { routeForResourceObject, type ResourceObjectRef } from "../resource-object";
import { RefLink } from "./RefLink";
import { ProjectWorkspace } from "./project/ProjectWorkspace";
import { RouteLink } from "./RouteLink";

export function ResourceObjectPage({
  page,
  objectRef,
  onBack,
  onTeamNote,
}: {
  page: ResourcePage;
  objectRef: ResourceObjectRef;
  onBack: () => void;
  onTeamNote?: (title: string) => void;
}) {
  if (objectRef.kind === "area") {
    const area = page.areas.find((item) => item.slug === objectRef.id);
    return area ? <AreaObject page={page} area={area} onBack={onBack} /> : <MissingObject objectRef={objectRef} onBack={onBack} />;
  }
  if (objectRef.kind === "goal") {
    const goal = page.goals.find((item) => item.slug === objectRef.id);
    return goal ? <GoalObject page={page} goal={goal} onBack={onBack} /> : <MissingObject objectRef={objectRef} onBack={onBack} />;
  }
  if (objectRef.kind === "project") {
    const project = page.projects.flatMap((group) => group.projects).find((item) => item.slug === objectRef.id);
    return project
      ? <ProjectWorkspace page={page} project={project} onBack={onBack} />
      : <MissingObject objectRef={objectRef} onBack={onBack} />;
  }
  if (objectRef.kind === "role") {
    const role = page.team.portal?.roster.find((item) => item.name === objectRef.id);
    return role ? <RoleObject page={page} role={role} onBack={onBack} onNote={onTeamNote} /> : <MissingObject objectRef={objectRef} onBack={onBack} />;
  }
  if (objectRef.kind === "team-resource") {
    const resource = page.team.portal?.resources.find((item) => item.name === objectRef.id);
    return resource ? <TeamResourceObject page={page} resource={resource} onBack={onBack} onNote={onTeamNote} /> : <MissingObject objectRef={objectRef} onBack={onBack} />;
  }

  const match = page.infra
    .flatMap((group) => group.items.map((item) => ({ item, category: group.category })))
    .find(({ item }) => item.name === objectRef.id || item.ref === objectRef.id || item.ref === `machine://${objectRef.id}`);
  return match
    ? <InfraObject page={page} item={match.item} category={match.category} onBack={onBack} />
    : <MissingObject objectRef={objectRef} onBack={onBack} />;
}

function AreaObject({
  page,
  area,
  onBack,
}: {
  page: ResourcePage;
  area: AreaCard;
  onBack: () => void;
}) {
  const goals = page.goals.filter((goal) => goal.area === area.slug);
  const projects = projectsBySlug(page, area.projects);
  return (
    <ObjectShell
      type="领域"
      title={area.title}
      id={area.slug}
      summary={area.why}
      summaryFallback="领域定义缺失"
      tags={[AREA_STATUS[area.status], `配额 ${area.budget}%`]}
      gap={area.attention?.note}
      evidence={{ label: "领域声明", href: `repo://one-creator/oc_app/modules/goal/adapters/declarations/areas.yaml#${area.slug}` }}
      onBack={onBack}
    >
      <ObjectSection title="维护标准">
        <TextOrUnknown value={area.standard} fallback="领域维护标准缺失" />
      </ObjectSection>
      <ObjectSection title="当前状态">
        <MetricGrid>
          <Metric label="声明配额" value={`${area.budget}%`} />
          <Metric label="实际份额" value={area.actual_share == null ? "未知" : `${area.actual_share}%`} />
          <Metric label="错配" value={area.mismatch == null ? "未知" : `${area.mismatch}pt`} tone={area.level === "high" || area.level === "warn"} />
          <Metric label="计算基准" value={area.basis ?? "未知"} />
        </MetricGrid>
      </ObjectSection>
      <ObjectSection title="一等对象">
        <div className="flex flex-wrap gap-1.5">
          {area.objects.map((name) => <Tag key={name}>{name}</Tag>)}
          {area.objects.length === 0 && <Muted>尚未声明</Muted>}
        </div>
        {!area.objects_backed && <p className="m-0 mt-2 text-xs" style={{ color: "var(--warn)" }}>这些对象目前只有名字，没有项目底座。</p>}
      </ObjectSection>
      <Relations
        groups={[
          { label: "阶段目标", items: goals.map((goal) => ({ label: goal.title, ref: { kind: "goal", id: goal.slug } })) },
          { label: "承载项目", items: projects.map((project) => ({ label: project.title, ref: { kind: "project", id: project.slug } })) },
        ]}
      />
      <RelatedActivity page={page} projectSlugs={projects.map((project) => project.slug)} messages={messagesFor(page, "area", area.slug)} />
    </ObjectShell>
  );
}

function GoalObject({
  page,
  goal,
  onBack,
}: {
  page: ResourcePage;
  goal: GoalCard;
  onBack: () => void;
}) {
  const area = page.areas.find((item) => item.slug === goal.area);
  const projects = projectsBySlug(page, goal.projects);
  return (
    <ObjectShell
      type="目标"
      title={goal.title}
      id={goal.slug}
      summary={goal.why}
      summaryFallback="目标定义缺失"
      tags={[GOAL_STATUS[goal.status], goal.horizon ? `期限 ${goal.horizon}` : "期限未知"]}
      gap={goal.attention?.note}
      evidence={{ label: "目标声明", href: `repo://one-creator/oc_app/modules/goal/adapters/declarations/goals.yaml#${goal.slug}` }}
      onBack={onBack}
    >
      <ObjectSection title="成功判据">
        {goal.success.length > 0 ? (
          <ul className="oc-object-list">
            {goal.success.map((item) => <li key={item}>{item}</li>)}
          </ul>
        ) : <Muted>目标成功判据缺失</Muted>}
      </ObjectSection>
      <ObjectSection title="基本信息">
        <PropertyGrid>
          <Property label="状态" value={GOAL_STATUS[goal.status]} />
          <Property label="期限" value={goal.horizon ?? "未知"} />
          <Property label="期限检查" value={goal.horizon_expired ? "已过期" : "未过期"} tone={goal.horizon_expired} />
        </PropertyGrid>
      </ObjectSection>
      <Relations
        groups={[
          { label: "所属领域", items: area ? [{ label: area.title, ref: { kind: "area", id: area.slug } }] : [] },
          { label: "承载项目", items: projects.map((project) => ({ label: project.title, ref: { kind: "project", id: project.slug } })) },
        ]}
      />
      <RelatedActivity page={page} projectSlugs={projects.map((project) => project.slug)} messages={messagesFor(page, "goal", goal.slug)} />
    </ObjectShell>
  );
}

function RoleObject({
  page,
  role,
  onBack,
  onNote,
}: {
  page: ResourcePage;
  role: TeamRole;
  onBack: () => void;
  onNote?: (title: string) => void;
}) {
  const project = role.project
    ? page.projects.flatMap((group) => group.projects).find((item) => item.slug === role.project)
    : undefined;
  const health = page.team.portal?.health.filter((item) => item.name === role.name) ?? [];
  return (
    <ObjectShell
      type="角色"
      title={role.name}
      id={role.name}
      summary={role.does}
      summaryFallback="角色尚未声明职责"
      tags={[role.division, role.hand, ...(role.is_orchestrator ? ["编排器"] : [])]}
      gap={health[0]?.detail}
      evidence={{ label: "角色声明", href: `repo://one-creator/oc_app/capabilities/team/profiles#${role.name}` }}
      onBack={onBack}
    >
      <ObjectSection title="身份">
        <PropertyGrid>
          <Property label="Division" value={role.division} />
          <Property label="执行 Hand" value={<RouteLink route={{
            v: "workbench", workbench: "center", runtime_resource: `hand:${role.hand}`,
          }} title="在运行中心查看这个 Hand 类型">{role.hand} →</RouteLink>} />
          <Property label="作用范围" value={project?.title ?? (role.project || "全局")} />
          <Property label="编排能力" value={role.is_orchestrator ? "有" : "无"} />
        </PropertyGrid>
      </ObjectSection>
      <Relations
        groups={[
          ...(project ? [{ label: "所属项目", items: [{ label: project.title, ref: { kind: "project", id: project.slug } as ResourceObjectRef }] }] : []),
          ...role.resources.map((group) => ({
            label: group.kind,
            items: group.names.map((name) => ({ label: name, ref: { kind: "team-resource", id: name } as ResourceObjectRef })),
          })),
        ]}
      />
      <RelatedActivity page={page} role={role.name} projectSlugs={project ? [project.slug] : []} messages={[]} />
      {onNote && <button type="button" className="oc-btn w-fit" onClick={() => onNote(`team · ${role.name}`)}>记一条到大脑</button>}
    </ObjectShell>
  );
}

function TeamResourceObject({
  page,
  resource,
  onBack,
  onNote,
}: {
  page: ResourcePage;
  resource: TeamResource;
  onBack: () => void;
  onNote?: (title: string) => void;
}) {
  const health = page.team.portal?.health.filter((item) => item.name === resource.name) ?? [];
  const gap = resource.orphan ? "没有任何角色使用这项资源" : health[0]?.detail;
  const backends = page.infra.flatMap((group) => group.items)
    .filter((item) => item.impacted_capabilities.includes(resource.name));
  return (
    <ObjectShell
      type="团队资源"
      title={resource.name}
      id={`${resource.kind}:${resource.name}`}
      summary={resource.does}
      summaryFallback="资源尚未声明用途"
      tags={[resource.kind, resource.source ?? "自建", ...(resource.division ? [resource.division] : [])]}
      gap={gap}
      evidence={{ label: "资源声明", href: `repo://one-creator/capability/core/catalog.yaml#${resource.name}` }}
      onBack={onBack}
    >
      <ObjectSection title="基本信息">
        <PropertyGrid>
          <Property label="类型" value={resource.kind} />
          <Property label="来源" value={resource.source ?? "自建"} />
          <Property label="Division" value={resource.division ?? "共享"} />
          <Property label="消费者" value={String(resource.consumers.length)} />
        </PropertyGrid>
      </ObjectSection>
      <Relations
        groups={[
          {
            label: "使用它的角色",
            items: resource.consumers.map((name) => ({ label: name, ref: { kind: "role", id: name } })),
          },
          {
            label: "基础设施后端",
            items: backends.map((item) => ({ label: item.title ?? item.name, ref: { kind: "infra", id: item.name } })),
          },
        ]}
      />
      {onNote && <button type="button" className="oc-btn w-fit" onClick={() => onNote(`team · ${resource.name}`)}>记一条到大脑</button>}
    </ObjectShell>
  );
}

function InfraObject({
  page,
  item,
  category,
  onBack,
}: {
  page: ResourcePage;
  item: InfraCapability;
  category: InfraCategory;
  onBack: () => void;
}) {
  const gap = item.health === "red"
    ? "体检为红，需要处理"
    : item.critical && !item.presence
      ? "承重能力当前不在手上"
      : item.critical && item.expectations.length === 0
        // no expectations does not mean healthy — it means you wouldn't
        // know if it broke; a component silently down for over a week
        // falls exactly in this tier
        ? "承重却没有任何断言看着它 —— 坏了不会有人知道"
        : undefined;
  const objectType = category === "手" ? "Hand" : category;
  const protocolPath = category === "机器"
    ? "substrate/machines/adapters/declaration_data/core/machines.yaml"
    : category === "手"
      ? "substrate/machines/adapters/declaration_data/core/hands.yaml"
      : "oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml";
  const machineId = item.machine_ref?.replace(/^machine:\/\//, "");
  const machine = machineId ? page.infra.flatMap((group) => group.items)
    .find((candidate) => candidate.name === machineId || candidate.ref === item.machine_ref) : undefined;
  const resources = (page.team.portal?.resources ?? [])
    .filter((resource) => item.impacted_capabilities.includes(resource.name));
  const messages = page.messages.filter((message) => message.origin?.kind === "infra" && message.origin.slug === item.name);
  return (
    <ObjectShell
      type="基础设施能力"
      title={item.title ?? item.name}
      id={item.ref}
      summary={item.description}
      summaryFallback="源未提供对象说明"
      tags={[objectType, item.engine ?? item.platform ?? item.layer, item.critical ? "承重" : "非承重"]}
      gap={gap}
      evidence={{ label: protocolPath, href: `repo://one-creator/${protocolPath}` }}
      onBack={onBack}
    >
      <ObjectSection title="基本信息">
        <PropertyGrid>
          <Property label="对象引用" value={item.ref} />
          <Property label="在手状态" value={item.presence ? "在手" : "未落实"} tone={!item.presence} />
          <Property label="健康" value={INFRA_HEALTH[item.health]} tone={item.health === "red"} />
          <Property label="能力桶" value={objectType} />
          <Property label="拓扑层" value={item.layer} />
          {item.platform && <Property label="平台" value={item.platform} />}
          {item.engine && <Property label="Engine" value={item.engine} />}
          {item.machine_ref && <Property label="Machine" value={item.machine_ref} />}
          {item.status && <Property label="状态" value={INFRA_STATUS[item.status]} tone={item.status !== "active"} />}
          {item.modes && <Property label="模式" value={item.modes.join(" · ")} />}
          <Property label="功能域" value={item.domain ?? "未声明"} />
          <Property label="承重" value={item.critical ? "是" : "否"} />
          <Property label="新鲜度" value={item.freshness ?? "未知"} />
        </PropertyGrid>
      </ObjectSection>
      <ObjectSection title="恢复方式">
        <TextOrUnknown value={item.recover_how} fallback="未声明恢复路径" />
      </ObjectSection>
      <Relations groups={[
        { label: "所在 Machine", items: machine ? [{ label: machine.title ?? machine.name, ref: { kind: "infra", id: machine.name } }] : [] },
        { label: "受影响团队资源", items: resources.map((resource) => ({ label: resource.name, ref: { kind: "team-resource", id: resource.name } })) },
      ]} />
      <ObjectSection title="谁在看着它">
        {item.expectations.length === 0 ? (
          <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
            一条断言都没有 —— 它不是健康，是没人在看。
          </p>
        ) : (
          <ul className="m-0 grid list-none gap-1 p-0">
            {item.expectations.map((e) => (
              <li key={e.name} className="flex items-baseline gap-2 text-xs">
                <span className="flex-none" style={{ color: e.state === "red" ? "var(--crit)" : "var(--muted)" }}>
                  {e.state === "ok" ? "✓" : e.state === "red" ? "✗" : "·"}
                </span>
                <span className="mono flex-none" style={{ color: "var(--ink)" }}>
                  {e.name}
                </span>
                {e.severity === "critical" && (
                  <span className="flex-none" style={{ color: "var(--warn)" }} title="红了会叫醒人">
                    ★
                  </span>
                )}
                <span className="min-w-0 flex-1" style={{ color: "var(--muted)" }}>
                  {e.detail}
                </span>
                <span className="flex-none text-[11px]" style={{ color: "var(--muted)" }}
                      title={e.source === "declared" ? "写在 substrate/machines/adapters/declaration_data/core/expectations.yaml 里" : "从节点的 doctor 字段派生"}>
                  {e.source === "declared" ? "声明" : "派生"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </ObjectSection>
      <RelatedActivity page={page} projectSlugs={[]} messages={messages} />
      <ObjectSection title="声明位置">
        <p className="mono m-0 break-all text-xs" style={{ color: item.declared_in ? "var(--ink-dim)" : "var(--muted)" }}>
          {item.declared_in ?? "源未提供"}
        </p>
      </ObjectSection>
    </ObjectShell>
  );
}

function ObjectShell({
  type,
  title,
  id,
  summary,
  summaryFallback,
  tags,
  gap,
  evidence,
  onBack,
  children,
}: {
  type: string;
  title: string;
  id: string;
  summary?: string;
  summaryFallback: string;
  tags: string[];
  gap?: string;
  evidence: Ref;
  onBack: () => void;
  children: ReactNode;
}) {
  return (
    <article className="oc-object-page">
      <header className="oc-object-head">
        <button type="button" className="oc-icon-btn oc-object-back" onClick={onBack} aria-label="返回域总览" title="返回域总览">
          <ArrowLeft size={16} aria-hidden />
        </button>
        <div className="min-w-0">
          <span className="oc-eyebrow">{type}</span>
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
            <h1 className="oc-page-title">{title}</h1>
            <span className="mono text-xs" style={{ color: "var(--muted)" }}>{id}</span>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {tags.map((tag) => <Tag key={tag}>{tag}</Tag>)}
          </div>
        </div>
      </header>

      <p className="oc-object-summary" style={{ color: summary ? "var(--ink-dim)" : "var(--muted)" }}>
        {summary || summaryFallback}
      </p>

      <div className="oc-object-gap" data-gap={gap ? "attention" : "clear"}>
        {gap ? <AlertTriangle size={16} aria-hidden /> : <CheckCircle2 size={16} aria-hidden />}
        <div>
          <span className="oc-eyebrow">当前 Gap</span>
          <p className="m-0 mt-1 text-sm">{gap ?? "当前没有已知缺口"}</p>
        </div>
      </div>

      <div className="oc-object-body">{children}</div>

      <footer className="oc-object-evidence">
        <span className="oc-eyebrow">真相源</span>
        <RefLink refItem={evidence} />
      </footer>
    </article>
  );
}

function ObjectSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="oc-object-section">
      <h2>{title}</h2>
      <div>{children}</div>
    </section>
  );
}

function Relations({
  groups,
}: {
  groups: { label: string; items: { label: string; ref: ResourceObjectRef }[] }[];
}) {
  if (groups.length === 0) return null;
  return (
    <ObjectSection title="关系">
      <div className="grid gap-3">
        {groups.map((group) => (
          <div key={group.label} className="grid gap-1.5">
            <span className="oc-eyebrow">{group.label}</span>
            {group.items.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {group.items.map((item) => (
                  <RouteLink key={`${item.ref.kind}:${item.ref.id}`} className="oc-chip"
                    route={routeForResourceObject(item.ref)}>{item.label} →</RouteLink>
                ))}
              </div>
            ) : <Muted>暂无关联对象</Muted>}
          </div>
        ))}
      </div>
    </ObjectSection>
  );
}

function RelatedActivity({
  page,
  projectSlugs,
  role,
  messages,
}: {
  page: ResourcePage;
  projectSlugs: string[];
  role?: string;
  messages: MessageItem[];
}) {
  void page;
  void projectSlugs;
  void role;
  if (messages.length === 0) return null;
  return (
    <ObjectSection title="当前活动">
      <div className="grid gap-2">
        {messages.map((message) => <RouteLink key={message.id} route={{ v: "home", mode: "queue", msg: message.id }}
          className="oc-object-row" title="回到今日消息">
          <span style={{ color: "var(--warn)" }}>{message.summary}</span><span>消息 →</span>
        </RouteLink>)}
      </div>
    </ObjectSection>
  );
}

function PropertyGrid({ children }: { children: ReactNode }) {
  return <dl className="oc-object-properties">{children}</dl>;
}

function Property({ label, value, tone }: { label: string; value: ReactNode; tone?: boolean }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd style={{ color: tone ? "var(--warn)" : "var(--ink)" }}>{value}</dd>
    </div>
  );
}

function MetricGrid({ children }: { children: ReactNode }) {
  return <div className="oc-object-metrics">{children}</div>;
}

function Metric({ label, value, tone }: { label: string; value: string; tone?: boolean }) {
  return (
    <div>
      <span className="oc-eyebrow">{label}</span>
      <strong className="mono" style={{ color: tone ? "var(--warn)" : "var(--ink)" }}>{value}</strong>
    </div>
  );
}

function Tag({ children }: { children: ReactNode }) {
  return <span className="oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>{children}</span>;
}

function TextOrUnknown({ value, fallback }: { value?: string; fallback: string }) {
  return <p className="m-0" style={{ color: value ? "var(--ink-dim)" : "var(--muted)" }}>{value || fallback}</p>;
}

function Muted({ children }: { children: ReactNode }) {
  return <span className="text-xs" style={{ color: "var(--muted)" }}>{children}</span>;
}

function MissingObject({ objectRef, onBack }: { objectRef: ResourceObjectRef; onBack: () => void }) {
  return (
    <section className="oc-object-page">
      <button type="button" className="oc-icon-btn" onClick={onBack} aria-label="返回域总览" title="返回域总览">
        <ArrowLeft size={16} aria-hidden />
      </button>
      <div>
        <span className="oc-eyebrow">对象不存在</span>
        <h1 className="oc-page-title">{objectRef.kind}:{objectRef.id}</h1>
        <p style={{ color: "var(--muted)" }}>目标资源不存在，或当前账号无权查看。</p>
      </div>
    </section>
  );
}

function projectsBySlug(page: ResourcePage, slugs: string[]): ProjectCard[] {
  const wanted = new Set(slugs);
  return page.projects.flatMap((group) => group.projects).filter((project) => wanted.has(project.slug));
}

function messagesFor(page: ResourcePage, kind: "area" | "goal" | "project", id: string): MessageItem[] {
  if (kind === "project") return page.messages.filter((message) => message.origin?.kind === "project" && message.origin.slug === id);
  return page.messages.filter((message) => message.evidence_ref.href.includes(`/${kind}/${id}/`));
}

const AREA_STATUS: Record<AreaCard["status"], string> = { active: "维护中", paused: "暂停", archived: "已归档" };
const GOAL_STATUS: Record<GoalCard["status"], string> = { active: "进行中", done: "已达成", dropped: "已放弃" };
const INFRA_HEALTH: Record<InfraCapability["health"], string> = {
  ok: "正常", red: "故障", skip: "未检", unknown: "未知",
};
const INFRA_STATUS: Record<NonNullable<InfraCapability["status"]>, string> = {
  active: "可用",
  planned: "计划中",
  offline: "离线",
  retired: "已退役",
};
