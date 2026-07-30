import { useEffect, useRef, useState } from "react";
import { Check, FilePlus2, ListPlus, X } from "lucide-react";
import type { ProjectCreateRequest } from "../../../contract/creation";
import { PROJECT_CATEGORY_VALUES } from "../../../contract/creation";
import type { WorkItemCreateLabels, WorkItemCreateRequest } from "../../../contract/work-item";
import type { CockpitSnapshot } from "../types";
import { createProject, createWorkItem } from "../api";
import { WORK_ITEM_LABEL_DIMENSIONS, workItemLabel } from "../work-item-labels";

type CreationKind = "work-item" | "project";
type SubmitState =
  | { kind: "idle" }
  | { kind: "sending" }
  | { kind: "sent"; label: string }
  | { kind: "error"; message: string };

interface WorkItemFormState {
  title: string;
  objective: string;
  project_ref: string;
  goal_refs: string[];
  assigned_agent_ref: string;
  success: string;
  constraints: string;
  tags: string;
  labels: WorkItemCreateLabels;
}

interface ProjectFormState {
  slug: string;
  title: string;
  content: string;
  area: string;
  goals: string[];
  category: string;
  division: string;
}

const CATEGORY_LABELS: Record<(typeof PROJECT_CATEGORY_VALUES)[number], string> = {
  os: "OC 系统", venture: "对外产品", knowledge: "知识", growth: "个人成长", ops: "运营", lab: "实验",
};

function lines(value: string): string[] {
  return value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
}

function tags(value: string): string[] {
  return [...new Set(value.split(/[\s,，]+/).map((tag) => tag.trim()).filter(Boolean))];
}

function required<T>(value: T | null | undefined, field: string): T {
  if (value == null || value === "") throw new Error(`创建草案缺 ${field}`);
  return value;
}

function workItemDefaults(snapshot: CockpitSnapshot): WorkItemFormState {
  const firstProject = snapshot.projects.flatMap((group) => group.projects)[0];
  const firstAgent = snapshot.team.portal?.roster[0];
  return {
    title: "",
    objective: "",
    project_ref: firstProject ? `project://${firstProject.slug}` : "",
    goal_refs: [],
    assigned_agent_ref: firstAgent ? `agent://${firstAgent.name}` : "",
    success: "",
    constraints: "",
    tags: "",
    labels: {
      kind: "feature",
      intent: "build",
      source: "founder",
      impact: "medium",
      urgency: "normal",
      risk: "low",
      horizon: "this-cycle",
      tags: [],
    },
  };
}

function projectDefaults(snapshot: CockpitSnapshot): ProjectFormState {
  return {
    slug: "",
    title: "",
    content: "",
    area: snapshot.areas.find((area) => area.status === "active")?.slug ?? "",
    goals: [],
    category: "lab",
    division: "",
  };
}

function workItemRequest(form: WorkItemFormState): WorkItemCreateRequest {
  const successCriteria = lines(form.success);
  if (!successCriteria.length) throw new Error("至少填写一条成功判据");
  return {
    request_id: `wi-${crypto.randomUUID()}`,
    title: required(form.title.trim(), "title"),
    objective: required(form.objective.trim(), "objective"),
    project_ref: required(form.project_ref, "project_ref"),
    goal_refs: form.goal_refs,
    assigned_agent_ref: required(form.assigned_agent_ref, "assigned_agent_ref"),
    success_criteria: successCriteria,
    constraints: lines(form.constraints),
    labels: {
      ...form.labels,
      tags: tags(form.tags),
    },
  };
}

function projectRequest(form: ProjectFormState): ProjectCreateRequest {
  return {
    slug: required(form.slug.trim(), "slug"),
    title: required(form.title.trim(), "title"),
    content: required(form.content.trim(), "content"),
    area: required(form.area, "area"),
    category: required(form.category, "category") as ProjectCreateRequest["category"],
    goals: form.goals,
    ...(form.division ? { division: form.division } : {}),
  };
}

export function CreateComposer({
  open,
  snapshot,
  onClose,
  onCreated,
}: {
  open: boolean;
  snapshot: CockpitSnapshot;
  onClose: () => void;
  onCreated: (kind: CreationKind, id: string) => void;
}) {
  const [kind, setKind] = useState<CreationKind>("work-item");
  const [workItem, setWorkItem] = useState<WorkItemFormState>(() => workItemDefaults(snapshot));
  const [project, setProject] = useState<ProjectFormState>(() => projectDefaults(snapshot));
  const [state, setState] = useState<SubmitState>({ kind: "idle" });
  const firstInput = useRef<HTMLInputElement>(null);
  const wasOpen = useRef(false);

  useEffect(() => {
    if (!open) {
      wasOpen.current = false;
      return;
    }
    if (wasOpen.current) return;
    wasOpen.current = true;
    setKind("work-item");
    setWorkItem(workItemDefaults(snapshot));
    setProject(projectDefaults(snapshot));
    setState({ kind: "idle" });
    window.setTimeout(() => firstInput.current?.focus(), 0);
  }, [open, snapshot]);

  useEffect(() => {
    if (!open) return;
    function keydown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", keydown);
    return () => document.removeEventListener("keydown", keydown);
  }, [open, onClose]);

  if (!open) return null;

  const projects = snapshot.projects.flatMap((group) => group.projects);
  const agents = snapshot.team.portal?.roster ?? [];
  const activeAreas = snapshot.areas.filter((area) => area.status === "active");
  const activeGoals = snapshot.goals.filter((goal) => goal.status === "active");

  function switchKind(next: CreationKind) {
    setKind(next);
    setState({ kind: "idle" });
  }

  async function submitDirect(event: React.FormEvent) {
    event.preventDefault();
    setState({ kind: "sending" });
    try {
      if (kind === "work-item") {
        const result = await createWorkItem(workItemRequest(workItem));
        setState({ kind: "sent", label: `工作项 ${result.id}` });
        onCreated(kind, result.id);
      } else {
        const request = projectRequest(project);
        await createProject(request);
        setState({ kind: "sent", label: `项目 ${request.slug}` });
        onCreated(kind, request.slug);
      }
    } catch (error) {
      setState({ kind: "error", message: error instanceof Error ? error.message : String(error) });
    }
  }

  return (
    <div className="oc-create-overlay" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section role="dialog" aria-modal="true" aria-labelledby="create-title" className="oc-create-dialog">
        <header className="oc-create-head">
          <div>
            <span className="oc-eyebrow">Founder write surface</span>
            <h2 id="create-title" className="m-0 text-[17px] font-semibold">新建</h2>
          </div>
          <button type="button" className="oc-icon-btn" onClick={onClose} aria-label="关闭新建窗口" title="关闭">
            <X size={16} aria-hidden />
          </button>
        </header>

        <div className="oc-create-switches">
          <div className="oc-segments" role="radiogroup" aria-label="创建对象">
            <button type="button" role="radio" aria-checked={kind === "work-item"} onClick={() => switchKind("work-item")}>
              <ListPlus size={14} aria-hidden />工作项
            </button>
            <button type="button" role="radio" aria-checked={kind === "project"} onClick={() => switchKind("project")}>
              <FilePlus2 size={14} aria-hidden />项目
            </button>
          </div>
        </div>

        <div className="oc-create-boundary">
          {kind === "work-item" ? "Brain 工作项 · A2A Task · 无执行 backend" : "Project 声明 · project_upsert · 默认 private"}
        </div>

        <div className="oc-create-body">
          {state.kind === "sent" ? (
            <div className="grid justify-items-start gap-3 py-6">
              <span className="oc-create-success"><Check size={16} aria-hidden /></span>
              <strong>{state.label} 已创建</strong>
              {kind === "project" && (
                <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
                  项目声明已写入。到实际项目目录运行 <span className="mono">oc join</span>，再完成本机锚、registry 与 board 接入。
                </p>
              )}
              <button type="button" className="oc-btn" onClick={onClose}>完成</button>
            </div>
          ) : (
            <form className="oc-create-form" onSubmit={submitDirect}>
              {kind === "work-item" ? (
                <>
                  <Field label="标题"><input ref={firstInput} required maxLength={160} value={workItem.title} onChange={(event) => setWorkItem({ ...workItem, title: event.target.value })} /></Field>
                  <Field label="目标" wide><textarea required rows={3} maxLength={8000} value={workItem.objective} onChange={(event) => setWorkItem({ ...workItem, objective: event.target.value })} /></Field>
                  <Field label="归属项目"><select required value={workItem.project_ref} onChange={(event) => setWorkItem({ ...workItem, project_ref: event.target.value })}>{projects.map((item) => <option key={item.slug} value={`project://${item.slug}`}>{item.title}</option>)}</select></Field>
                  <Field label="负责 Agent"><select required value={workItem.assigned_agent_ref} onChange={(event) => setWorkItem({ ...workItem, assigned_agent_ref: event.target.value })}>{agents.map((item) => <option key={item.name} value={`agent://${item.name}`}>{item.name} · {item.does}</option>)}</select></Field>
                  <Field label="成功判据（每行一条）" wide><textarea required rows={3} value={workItem.success} onChange={(event) => setWorkItem({ ...workItem, success: event.target.value })} /></Field>
                  <Field label="约束（可选，每行一条）" wide><textarea rows={2} value={workItem.constraints} onChange={(event) => setWorkItem({ ...workItem, constraints: event.target.value })} /></Field>
                  {WORK_ITEM_LABEL_DIMENSIONS.map((dimension) => (
                    <Field key={dimension.key} label={dimension.label}>
                      <select value={workItem.labels[dimension.key]} onChange={(event) => setWorkItem({
                        ...workItem,
                        labels: { ...workItem.labels, [dimension.key]: event.target.value },
                      })}>
                        {dimension.values.map((value) => <option key={value} value={value}>{workItemLabel(value)}</option>)}
                      </select>
                    </Field>
                  ))}
                  <Field label="自由标签（逗号分隔）"><input value={workItem.tags} onChange={(event) => setWorkItem({ ...workItem, tags: event.target.value })} placeholder="task-plane, cockpit" /></Field>
                  <GoalChecks goals={activeGoals} selected={workItem.goal_refs.map((ref) => ref.slice("goal://".length))} onChange={(selected) => setWorkItem({ ...workItem, goal_refs: selected.map((slug) => `goal://${slug}`) })} />
                </>
              ) : (
                <>
                  <Field label="Slug"><input ref={firstInput} required pattern="[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?" maxLength={64} value={project.slug} onChange={(event) => setProject({ ...project, slug: event.target.value.toLowerCase() })} /></Field>
                  <Field label="名称"><input required maxLength={80} value={project.title} onChange={(event) => setProject({ ...project, title: event.target.value })} /></Field>
                  <Field label="项目路由描述" wide><textarea required rows={4} maxLength={20000} value={project.content} onChange={(event) => setProject({ ...project, content: event.target.value })} /></Field>
                  <Field label="归属领域"><select required value={project.area} onChange={(event) => setProject({ ...project, area: event.target.value })}>{activeAreas.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select></Field>
                  <Field label="项目性质"><select value={project.category} onChange={(event) => setProject({ ...project, category: event.target.value as ProjectFormState["category"] })}>{PROJECT_CATEGORY_VALUES.map((value) => <option key={value} value={value}>{CATEGORY_LABELS[value]}</option>)}</select></Field>
                  <Field label="归属职能（可选）"><select value={project.division} onChange={(event) => setProject({ ...project, division: event.target.value })}><option value="">未归属</option>{snapshot.team.divisions.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}</select></Field>
                  <GoalChecks goals={activeGoals} selected={project.goals} onChange={(goals) => setProject({ ...project, goals })} />
                </>
              )}
              <SubmitRow state={state} disabled={kind === "work-item" ? !projects.length || !agents.length : !activeAreas.length} />
            </form>
          )}
          {state.kind === "error" && <p className="m-0 text-xs" role="alert" style={{ color: "var(--warn)" }}>{state.message}</p>}
        </div>
      </section>
    </div>
  );
}

function Field({ label, wide = false, children }: { label: string; wide?: boolean; children: React.ReactNode }) {
  return <label className={wide ? "oc-create-field oc-create-wide" : "oc-create-field"}><span>{label}</span>{children}</label>;
}

function GoalChecks({ goals, selected, onChange }: {
  goals: CockpitSnapshot["goals"];
  selected: string[];
  onChange: (values: string[]) => void;
}) {
  if (!goals.length) return null;
  return (
    <fieldset className="oc-create-goals oc-create-wide">
      <legend>服务目标（可选）</legend>
      <div>
        {goals.map((goal) => (
          <label key={goal.slug}>
            <input type="checkbox" checked={selected.includes(goal.slug)} onChange={(event) => onChange(event.target.checked ? [...selected, goal.slug] : selected.filter((value) => value !== goal.slug))} />
            <span>{goal.title}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function SubmitRow({ state, disabled }: { state: SubmitState; disabled: boolean }) {
  return (
    <div className="oc-create-submit oc-create-wide">
      <span>{disabled ? "当前 authority 没有可用选项" : "确认后直接写入私域 authority"}</span>
      <button type="submit" className="action-primary oc-btn" disabled={disabled || state.kind === "sending"}>
        {state.kind === "sending" ? "创建中…" : "确认创建"}
      </button>
    </div>
  );
}
