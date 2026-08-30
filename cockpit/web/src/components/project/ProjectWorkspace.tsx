import { AlertTriangle, ArrowLeft, CheckCircle2 } from "lucide-react";
import type { ReactNode } from "react";
import { useParam } from "../../url";
import { PROJECT_CATEGORY_LABEL, type ResourceObjectRef } from "../../resource-object";
import { RefLink } from "../RefLink";
import { IntentTab } from "./IntentTab";
import { MemoryTab } from "./MemoryTab";
import { WorkItemTab } from "./WorkItemTab";
import { ProjectTasksTab } from "./ProjectTasksTab";
import type { MessageItem, ProjectCard, Ref } from "../../types";
import type { ResourcePage } from "../../../../contract/experience";
import type { WorkItemProjection } from "../../../../contract/work-item";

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
 * memory, its intent, its work items" — because each of those is a place you go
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
  { key: "legacy", label: "历史工作项" },
] as const;

type TabKey = (typeof TABS)[number]["key"];

const WORKITEM_STATE: Record<WorkItemProjection["execution_state"], string> = {
  pending: "绑定中",
  ready: "待启动",
  running: "进行中",
  blocked: "阻塞",
  "awaiting-acceptance": "待整体验收",
  completed: "已完成",
  canceled: "已取消",
  unknown: "未知",
};

const SUBSTRATE_LABEL: Record<string, string> = {
  t0: "t0 裸目录",
  t1: "t1 本地 git",
  t2: "t2 远端可达",
};

export function ProjectWorkspace({
  page,
  project,
  onBack,
  onOpen,
  onOpenWorkItem,
}: {
  page: ResourcePage;
  project: ProjectCard;
  onBack: () => void;
  onOpen: (ref: ResourceObjectRef) => void;
  onOpenWorkItem?: (id: string) => void;
}) {
  const [tabRaw, setTab] = useParam("ptab", { defaultValue: "overview" });
  const tab = (TABS.some((item) => item.key === tabRaw) ? tabRaw : "overview") as TabKey;

  const area = page.areas.find((item) => item.slug === project.area);
  const goals = page.goals.filter((goal) => project.goals?.includes(goal.slug));
  const gap = project.attention?.note;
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
  const activity = page.workitems?.filter(
    (item) => item.project.href === `project://${project.slug}`,
  ) ?? [];
  const workitemCount = page.workitems == null ? undefined : activity.length;

  const badge: Partial<Record<TabKey, { count: number; tone?: boolean; title: string }>> = {
    intent: unsettled > 0
      ? { count: unsettled, tone: true, title: `${unsettled} 条还没裁决的前提` }
      : undefined,
    memory: project.memory_refs?.length
      ? { count: project.memory_refs.length, title: "已索引的记忆文档" }
      : undefined,
    legacy: workitemCount ? { count: workitemCount, title: "迁移前的 WorkItem 兼容数据" } : undefined,
  };

  return (
    <article className="oc-object-page">
      <header className="oc-object-head">
        <button
          type="button"
          className="oc-icon-btn oc-object-back"
          onClick={onBack}
          aria-label="返回域总览"
          title="返回域总览"
        >
          <ArrowLeft size={16} aria-hidden />
        </button>
        <div className="min-w-0">
          <span className="oc-eyebrow">项目</span>
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
            <h1 className="oc-page-title">{project.title}</h1>
            <span className="mono text-xs" style={{ color: "var(--muted)" }}>{project.slug}</span>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Tag>{PROJECT_CATEGORY_LABEL[project.category] ?? project.category}</Tag>
            <Tag>{project.exposure === "public" ? "公开" : "私域"}</Tag>
            <Tag>{SUBSTRATE_LABEL[project.substrate] ?? project.substrate}</Tag>
          </div>
        </div>
      </header>

      <p
        className="oc-object-summary"
        style={{ color: project.description ? "var(--ink-dim)" : "var(--muted)" }}
      >
        {project.description || "项目声明缺少 description，当前没有可用于派活的路由面"}
      </p>

      <div className="oc-object-gap" data-gap={gap ? "attention" : "clear"}>
        {gap ? <AlertTriangle size={16} aria-hidden /> : <CheckCircle2 size={16} aria-hidden />}
        <div>
          <span className="oc-eyebrow">当前 Gap</span>
          <p className="m-0 mt-1 text-sm">{gap ?? "当前没有已知缺口"}</p>
        </div>
      </div>

      <div className="oc-lensbar" role="tablist" aria-label="项目工作台">
        {TABS.map((item) => {
          const mark = badge[item.key];
          return (
            <button
              key={item.key}
              type="button"
              role="tab"
              aria-selected={tab === item.key}
              className="oc-lens"
              onClick={() => setTab(item.key === "overview" ? "" : item.key)}
              title={mark?.title}
            >
              {item.label}
              {mark && (
                <span
                  className="mono ml-1 text-[11px]"
                  style={{ color: mark.tone ? "var(--warn)" : "var(--muted)" }}
                >
                  {mark.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div className="oc-object-body">
        {tab === "overview" && (
          <OverviewTab
            project={project}
            area={area}
            goals={goals}
            messages={messages}
            activity={activity}
            onOpen={onOpen}
            onOpenWorkItem={onOpenWorkItem}
          />
        )}
        {tab === "intent" && <IntentTab graph={project.project_intent} slug={project.slug} />}
        {tab === "memory" && <MemoryTab refs={project.memory_refs} slug={project.slug} />}
        {tab === "work" && <ProjectTasksTab slug={project.slug} />}
        {tab === "legacy" && (
          <WorkItemTab
            workitems={page.workitems}
            slug={project.slug}
            onOpenWorkItem={onOpenWorkItem}
          />
        )}
      </div>

      <footer className="oc-object-evidence">
        <span className="oc-eyebrow">真相源</span>
        <RefLink
          refItem={{
            label: "项目声明",
            href: `repo://one-creator/oc_app/modules/project/adapters/declarations/data/${project.slug}.yaml`,
          }}
        />
      </footer>
    </article>
  );
}

function OverviewTab({
  project,
  area,
  goals,
  messages,
  activity,
  onOpen,
  onOpenWorkItem,
}: {
  project: ProjectCard;
  area?: { slug: string; title: string };
  goals: { slug: string; title: string }[];
  messages: MessageItem[];
  activity: WorkItemProjection[];
  onOpen: (ref: ResourceObjectRef) => void;
  onOpenWorkItem?: (id: string) => void;
}) {
  const cardsKnown = project.running != null;
  return (
    <>
      <Section title="基本信息">
        <dl className="oc-object-properties">
          <Property label="项目性质" value={PROJECT_CATEGORY_LABEL[project.category] ?? project.category} />
          <Property label="归属职能" value={project.division ?? "未归属"} />
          <Property label="可达性" value={SUBSTRATE_LABEL[project.substrate] ?? project.substrate} />
          <Property label="暴露面" value={project.exposure === "public" ? "公开" : "私域"} />
          <Property label="看板" value={project.board ?? "未接线"} />
        </dl>
      </Section>

      <Section title="工作存量">
        <div className="oc-object-metrics">
          {/* unknown is rendered as "未知", never as 0: an unwired board and an
              idle project are different facts and must not look identical */}
          <Metric label="运行" value={cardsKnown ? String(project.running) : "未知"} />
          <Metric label="阻塞" value={cardsKnown ? String(project.blocked) : "未知"} tone={(project.blocked ?? 0) > 0} />
          <Metric label="待办" value={cardsKnown ? String(project.ready) : "未知"} />
          <Metric label="运行实例" value={String(project.instances?.length ?? 0)} />
        </div>
        {project.instances && project.instances.length > 0 && (
          <div className="mt-3 grid gap-1.5">
            {project.instances.map((instance) => (
              <div key={`${instance.kind}:${instance.name}`} className="oc-object-row">
                <span className="mono">{instance.name}</span>
                <span>{instance.kind} · {instance.state}</span>
                {instance.detail && <span className="truncate" title={instance.detail}>{instance.detail}</span>}
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section title="关系">
        <div className="grid gap-3">
          <Relation
            label="战略归属"
            items={area ? [{ label: area.title, ref: { kind: "area", id: area.slug } as ResourceObjectRef }] : []}
            onOpen={onOpen}
          />
          <Relation
            label="服务目标"
            items={goals.map((goal) => ({
              label: goal.title,
              ref: { kind: "goal", id: goal.slug } as ResourceObjectRef,
            }))}
            onOpen={onOpen}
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

      {/* What is happening right now, without a click.
          The work-item tab holds the full list — roles, exceptions, a row you
          can open. This is the glance: landing on a project and having to pick
          a tab before learning anything is in motion would make the page worse
          than the stacked version it replaced, and a contract test rightly
          holds this page to showing its current activity. Summary and detail,
          the same relation the board counts have with the board itself. */}
      {(activity.length > 0 || messages.length > 0) && (
        <Section title="当前活动">
          <div className="grid gap-2">
            {activity.map((item) => (
              <button
                key={item.id}
                type="button"
                className="oc-object-row w-full text-left"
                onClick={() => onOpenWorkItem?.(item.id)}
                disabled={!onOpenWorkItem}
              >
                <span style={{ color: "var(--ink)" }}>{item.title}</span>
                <span>
                  {WORKITEM_STATE[item.execution_state]}
                  {" · "}
                  {item.current_roles?.map((role) => role.label).join("、") || "Role 不可知"}
                </span>
              </button>
            ))}
            {messages.map((message) => (
              <div key={message.id} className="oc-object-row">
                <span style={{ color: "var(--warn)" }}>{message.summary}</span>
                <span>消息</span>
              </div>
            ))}
          </div>
        </Section>
      )}
    </>
  );
}

function Relation({
  label,
  items,
  onOpen,
}: {
  label: string;
  items: { label: string; ref: ResourceObjectRef }[];
  onOpen: (ref: ResourceObjectRef) => void;
}) {
  return (
    <div className="grid gap-1.5">
      <span className="oc-eyebrow">{label}</span>
      {items.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {items.map((item) => (
            <button
              key={`${item.ref.kind}:${item.ref.id}`}
              type="button"
              className="oc-chip"
              onClick={() => onOpen(item.ref)}
            >
              {item.label}
            </button>
          ))}
        </div>
      ) : (
        <span className="text-xs" style={{ color: "var(--muted)" }}>暂无关联对象</span>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="oc-object-section">
      <h2>{title}</h2>
      <div>{children}</div>
    </section>
  );
}

function Property({ label, value, tone }: { label: string; value: string; tone?: boolean }) {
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
