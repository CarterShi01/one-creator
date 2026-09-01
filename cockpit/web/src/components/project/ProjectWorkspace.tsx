import { AlertTriangle, ArrowLeft, ArrowRight, CheckCircle2 } from "lucide-react";
import type { ReactNode } from "react";
import { useParam } from "../../url";
import { PROJECT_CATEGORY_LABEL, routeForResourceObject, type ResourceObjectRef } from "../../resource-object";
import { RefLink } from "../RefLink";
import { IntentTab } from "./IntentTab";
import { MemoryTab } from "./MemoryTab";
import { ProjectTasksTab } from "./ProjectTasksTab";
import type { MessageItem, ProjectCard, Ref } from "../../types";
import type { ResourcePage } from "../../../../contract/experience";
import { RouteLink } from "../RouteLink";
import { Button, PageScaffold, PageTabs } from "../../ui";

/**
 * One project, as a workspace rather than a page of sections.
 *
 * The project page used to stack every section vertically, which worked while a
 * project card was four counts and two link lists. It stops working the moment
 * each section has real depth: an intent graph, a memory document and a work
 * item list cannot share one scroll column without each being squeezed into a
 * preview of itself.
 *
 * Tabs make the actual ask expressible — "in one project I should see its
 * memory, its intent, its tasks" — because each of those is a place you go
 * to and stay in for a while, not a strip you glance at on the way past.
 *
 * **What belongs to a project is memory**, plus its intent graph and its work
 * items. Central Desk deliberately does not appear here: it is a principal-
 * scoped space for unsorted and common files that are explicitly *not* a
 * project's, so anchoring a tab into it would invent a project↔Desk binding
 * the storage model does not have. A project's own documents live in
 * `project.memory` and `work.unit`, both owned by the Memory authority.
 *
 * The active tab lives in the URL for the same reason the project list's
 * grouping dimension does: "monge-ai's intent graph" is a thing worth
 * bookmarking and sending to someone.
 */

const TABS = [
  { key: "overview", label: "概览" },
  { key: "intent", label: "意图" },
  { key: "memory", label: "记忆" },
  { key: "work", label: "任务" },
] as const;

type TabKey = (typeof TABS)[number]["key"];

const SUBSTRATE_LABEL: Record<string, string> = {
  t0: "t0 裸目录",
  t1: "t1 本地 git",
  t2: "t2 远端可达",
};

export function ProjectWorkspace({
  page,
  project,
  onBack,
}: {
  page: ResourcePage;
  project: ProjectCard;
  onBack: () => void;
}) {
  const [tabRaw, setTab] = useParam("ptab", { defaultValue: "overview" });
  const tab = (TABS.some((item) => item.key === tabRaw) ? tabRaw : "overview") as TabKey;

  const area = page.areas.find((item) => item.slug === project.area);
  const goals = page.goals.filter((goal) => project.goals?.includes(goal.slug));
  // messages this project raised, matched the same way the other object pages
  // match theirs
  const messages = page.messages.filter(
    (message) => message.origin?.kind === "project" && message.origin.slug === project.slug,
  );

  // badge counts sit on the tab labels, so the reason to open a tab is visible
  // without opening it. `null` sources contribute nothing rather than a zero —
  // an unreadable graph must not advertise itself as empty
  const unsettled = (project.project_intent?.nodes ?? []).filter(
    (node) => node.kind === "assumption" && (node.truth === "unknown" || node.truth === "refuted"),
  ).length;
  const gap = project.attention?.note ?? (unsettled > 0
    ? `${unsettled} 条关键前提仍未验证；继续投入前先补证据或明确接受风险`
    : undefined);
  const badge: Partial<Record<TabKey, { count: number; tone?: boolean; title: string }>> = {
    intent: unsettled > 0
      ? { count: unsettled, tone: true, title: `${unsettled} 条还没裁决的前提` }
      : undefined,
    memory: project.memory_refs?.length
      ? { count: project.memory_refs.length, title: "已索引的记忆文档" }
      : undefined,
  };
  const tabItems = TABS.map((item) => ({
    ...item,
    badge: badge[item.key]?.count,
    hint: badge[item.key]?.title,
  }));

  return (
    <PageScaffold
      eyebrow={`项目 · ${project.slug}`}
      title={project.title}
      description={project.description || "项目声明缺少 description，当前没有可用于派活的路由面"}
      actions={<Button variant="quiet" onPress={onBack}><ArrowLeft size={15} aria-hidden />返回项目列表</Button>}
    >
      <div className="oc-project-context" aria-label="项目上下文">
        <div className="oc-project-context-item">
          <span className="oc-eyebrow">战略归属</span>
          <div className="oc-project-path">
            {area ? <RouteLink route={routeForResourceObject({ kind: "area", id: area.slug })}>{area.title}</RouteLink> : <span>未归属 Area</span>}
            <span aria-hidden>›</span>
            {goals.length ? goals.map((goal) => <RouteLink key={goal.slug} route={routeForResourceObject({ kind: "goal", id: goal.slug })}>{goal.title}</RouteLink>) : <span>未承接 Goal</span>}
            <span aria-hidden>›</span><strong>{project.title}</strong>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Tag>{PROJECT_CATEGORY_LABEL[project.category] ?? project.category}</Tag>
            <Tag>{project.exposure === "public" ? "公开" : "私域"}</Tag>
            <Tag>{SUBSTRATE_LABEL[project.substrate] ?? project.substrate}</Tag>
          </div>
        </div>
        <div className="oc-project-context-item" data-tone={gap ? "attention" : "clear"}>
          <span className="oc-eyebrow">当前状态</span>
          <div className="oc-project-context-status">
            {gap ? <AlertTriangle size={16} aria-hidden /> : <CheckCircle2 size={16} aria-hidden />}
            <p>{gap ?? "当前没有已知缺口"}</p>
          </div>
        </div>
        <div className="oc-project-context-item">
          <span className="oc-eyebrow">建议下一步</span>
          {unsettled > 0 ? (
            <RouteLink className="oc-project-next" route={{ v: "map", kind: "projects", obj: `project:${project.slug}`, ptab: "intent" }}>
              裁决 {unsettled} 条未验证前提 <ArrowRight size={14} aria-hidden />
            </RouteLink>
          ) : (
            <RouteLink className="oc-project-next" route={{ v: "map", kind: "projects", obj: `project:${project.slug}`, ptab: "work" }}>
              查看并推进项目任务 <ArrowRight size={14} aria-hidden />
            </RouteLink>
          )}
        </div>
      </div>

      <PageTabs items={tabItems} selectedKey={tab} onSelectionChange={(next) => setTab(next === "overview" ? "" : next)} ariaLabel="项目工作台">
        <div className="oc-object-body">
        {tab === "overview" && (
          <OverviewTab
            project={project}
            area={area}
            goals={goals}
            messages={messages}
          />
        )}
        {tab === "intent" && <IntentTab graph={project.project_intent} slug={project.slug} />}
        {tab === "memory" && <MemoryTab refs={project.memory_refs} slug={project.slug} />}
        {tab === "work" && <ProjectTasksTab slug={project.slug} />}
        </div>
      </PageTabs>

      <footer className="oc-object-evidence">
        <span className="oc-eyebrow">真相源</span>
        <RefLink
          refItem={{
            label: "项目声明",
            href: `repo://one-creator/oc_app/modules/project/adapters/declarations/data/${project.slug}.yaml`,
          }}
        />
      </footer>
    </PageScaffold>
  );
}

function OverviewTab({
  project,
  area,
  goals,
  messages,
}: {
  project: ProjectCard;
  area?: { slug: string; title: string };
  goals: { slug: string; title: string }[];
  messages: MessageItem[];
}) {
  const cardsKnown = project.running != null;
  return (
    <div className="oc-project-overview">
      <Section title="当前工作" className="oc-project-overview-primary">
        <div className="oc-object-metrics">
          {/* unknown is rendered as "未知", never as 0: an unwired board and an
              idle project are different facts and must not look identical */}
          <Metric label="运行" value={cardsKnown ? String(project.running) : "未知"} />
          <Metric label="阻塞" value={cardsKnown ? String(project.blocked) : "未知"} tone={(project.blocked ?? 0) > 0} />
          <Metric label="待办" value={cardsKnown ? String(project.ready) : "未知"} />
          <Metric label="运行实例" value={String(project.instances?.length ?? 0)} />
        </div>
        <RouteLink className="oc-btn mt-3 w-fit" route={{ v: "map", kind: "projects", obj: `project:${project.slug}`, ptab: "work" }}>
          打开项目任务 →
        </RouteLink>
        {messages.length > 0 && (
          <div className="mt-4 grid gap-2">
            <span className="oc-eyebrow">需要关注</span>
            {messages.map((message) => (
              <RouteLink key={message.id} className="oc-object-row" title="回到今日消息"
                route={{ v: "home", mode: "queue", msg: message.id }}>
                <span style={{ color: "var(--warn)" }}>{message.summary}</span>
                <span>消息 →</span>
              </RouteLink>
            ))}
          </div>
        )}
      </Section>

      <Section title="项目配置">
        <dl className="oc-object-properties">
          <Property label="项目性质" value={PROJECT_CATEGORY_LABEL[project.category] ?? project.category} />
          <Property label="归属职能" value={project.division ? (
            <RouteLink route={{ v: "map", kind: "team", division: project.division }} title={`在团队中查看 ${project.division}`}>
              {project.division} →
            </RouteLink>
          ) : "未归属"} />
          <Property label="可达性" value={SUBSTRATE_LABEL[project.substrate] ?? project.substrate} />
          <Property label="暴露面" value={project.exposure === "public" ? "公开" : "私域"} />
          <Property label="看板" value={project.board ? (
            <RouteLink route={{ v: "map", kind: "projects", obj: `project:${project.slug}`, ptab: "work" }} title="打开项目任务">
              {project.board} →
            </RouteLink>
          ) : "未接线"} />
        </dl>
      </Section>

      {project.instances && project.instances.length > 0 && (
        <Section title="运行实例" className="oc-project-overview-wide">
          <div className="grid gap-1.5">
            {project.instances.map((instance) => (
              <div key={`${instance.kind}:${instance.name}`} className="oc-object-row">
                {instance.ref
                  ? <RefLink refItem={{ label: instance.name, href: instance.ref }} />
                  : <span className="mono">{instance.name}</span>}
                <span>{instance.kind} · {instance.state}</span>
                {instance.detail && <span className="truncate" title={instance.detail}>{instance.detail}</span>}
              </div>
            ))}
          </div>
        </Section>
      )}

      <Section title="关系与承接">
        <div className="grid gap-3">
          <Relation
            label="战略归属"
            items={area ? [{ label: area.title, ref: { kind: "area", id: area.slug } as ResourceObjectRef }] : []}
          />
          <Relation
            label="服务目标"
            items={goals.map((goal) => ({
              label: goal.title,
              ref: { kind: "goal", id: goal.slug } as ResourceObjectRef,
            }))}
          />
        </div>
      </Section>

      {project.resource_refs && project.resource_refs.length > 0 && (
        <Section title="资源目录">
          <div className="grid gap-1.5">
            {project.resource_refs.map((item: Ref) => <RefLink key={item.href} refItem={item} />)}
          </div>
        </Section>
      )}

    </div>
  );
}

function Relation({
  label,
  items,
}: {
  label: string;
  items: { label: string; ref: ResourceObjectRef }[];
}) {
  return (
    <div className="grid gap-1.5">
      <span className="oc-eyebrow">{label}</span>
      {items.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {items.map((item) => (
            <RouteLink
              key={`${item.ref.kind}:${item.ref.id}`}
              className="oc-chip"
              route={routeForResourceObject(item.ref)}
            >
              {item.label} →
            </RouteLink>
          ))}
        </div>
      ) : (
        <span className="text-xs" style={{ color: "var(--muted)" }}>暂无关联对象</span>
      )}
    </div>
  );
}

function Section({ title, children, className }: { title: string; children: ReactNode; className?: string }) {
  return (
    <section className={`oc-object-section ${className ?? ""}`.trim()}>
      <h2>{title}</h2>
      <div>{children}</div>
    </section>
  );
}

function Property({ label, value, tone }: { label: string; value: ReactNode; tone?: boolean }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd style={{ color: tone ? "var(--warn)" : "var(--ink)" }}>{value}</dd>
    </div>
  );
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
  return (
    <span className="oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
      {children}
    </span>
  );
}
