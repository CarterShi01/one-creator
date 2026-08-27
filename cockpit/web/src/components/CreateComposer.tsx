import { useEffect, useRef, useState } from "react";
import { Check, X } from "lucide-react";
import type { ProjectCreateRequest } from "../../../contract/creation";
import { PROJECT_CATEGORY_VALUES } from "../../../contract/creation";
import type { WorkItemCreateLabels, WorkItemCreateRequest } from "../../../contract/work-item";
import type { CreateOptions } from "../../../contract/experience";
import { createProject, createWorkItem } from "../api";
import { WORK_ITEM_LABEL_DIMENSIONS, workItemLabel } from "../work-item-labels";
import { useModalFocus } from "../modal-focus";

export type CreationKind = "work-item" | "project";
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
  coordinator_role_ref: string;
  required_role_refs: string[];
  allowed_role_refs: string[];
  preferred_hand_refs: string[];
  allowed_hand_refs: string[];
  workflow_ref: string;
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

function workItemDefaults(snapshot: CreateOptions, creatorSource: "founder" | "partner"): WorkItemFormState {
  const firstProject = snapshot.projects.flatMap((group) => group.projects)[0];
  const roles = snapshot.team.portal?.roster ?? [];
  const hands = snapshot.infra.flatMap((group) => group.category === "手" ? group.items : [])
    .filter((item) => item.status == null || item.status === "active");
  return {
    title: "",
    objective: "",
    project_ref: firstProject ? `project://${firstProject.slug}` : "",
    goal_refs: [],
    coordinator_role_ref: roles[0] ? `agent://${roles[0].name}` : "",
    required_role_refs: [],
    allowed_role_refs: roles.map((role) => `agent://${role.name}`),
    preferred_hand_refs: [],
    allowed_hand_refs: hands.map((hand) => hand.ref),
    workflow_ref: "",
    success: "",
    constraints: "",
    tags: "",
    labels: {
      kind: "feature",
      intent: "build",
      source: creatorSource,
      impact: "medium",
      urgency: "normal",
      risk: "low",
      horizon: "this-cycle",
      tags: [],
    },
  };
}

function projectDefaults(snapshot: CreateOptions): ProjectFormState {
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
    request_id: crypto.randomUUID(),
    title: required(form.title.trim(), "title"),
    objective: required(form.objective.trim(), "objective"),
    project_ref: required(form.project_ref, "project_ref"),
    goal_refs: form.goal_refs,
    success_criteria: successCriteria,
    constraints: lines(form.constraints),
    labels: {
      ...form.labels,
      tags: tags(form.tags),
    },
    execution_policy: {
      coordinator_role_ref: form.coordinator_role_ref || null,
      required_role_refs: form.required_role_refs,
      allowed_role_refs: form.allowed_role_refs,
      preferred_hand_refs: form.preferred_hand_refs,
      allowed_hand_refs: form.allowed_hand_refs,
      workflow_ref: form.workflow_ref.trim() || null,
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

const KIND_TITLE: Record<CreationKind, string> = {
  "work-item": "新建工作项",
  project: "新建项目",
};

/**
 * A deterministic creation form. What gets created is decided by the page
 * that opens it, never re-asked in the dialog — clicking in from the run
 * page means creating a work item, from the project page means creating a
 * project. A global "new" button looks like one entry point for creating
 * anything, but it's actually re-asking a question the page has already answered.
 */
export function CreateComposer({
  open,
  kind,
  snapshot,
  onClose,
  onCreated,
  creatorSource,
}: {
  open: boolean;
  kind: CreationKind;
  snapshot: CreateOptions;
  onClose: () => void;
  onCreated: (kind: CreationKind, id: string) => void;
  creatorSource: "founder" | "partner";
}) {
  const [workItem, setWorkItem] = useState<WorkItemFormState>(() => workItemDefaults(snapshot, creatorSource));
  const [project, setProject] = useState<ProjectFormState>(() => projectDefaults(snapshot));
  const [state, setState] = useState<SubmitState>({ kind: "idle" });
  const firstInput = useRef<HTMLInputElement>(null);
  const dialogRef = useRef<HTMLElement>(null);
  const wasOpen = useRef(false);

  useEffect(() => {
    if (!open) {
      wasOpen.current = false;
      return;
    }
    if (wasOpen.current) return;
    wasOpen.current = true;
    setWorkItem(workItemDefaults(snapshot, creatorSource));
    setProject(projectDefaults(snapshot));
    setState({ kind: "idle" });
  }, [open, snapshot, creatorSource]);
  useModalFocus(open, dialogRef, onClose, firstInput);

  if (!open) return null;

  const projects = snapshot.projects.flatMap((group) => group.projects);
  const roles = snapshot.team.portal?.roster ?? [];
  const hands = snapshot.infra.flatMap((group) => group.category === "手" ? group.items : [])
    .filter((item) => item.status == null || item.status === "active");
  const activeAreas = snapshot.areas.filter((area) => area.status === "active");
  const activeGoals = snapshot.goals.filter((goal) => goal.status === "active");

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
      <section ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="create-title" className="oc-create-dialog">
        <header className="oc-create-head">
          <div>
            <span className="oc-eyebrow">创建提案</span>
            <h2 id="create-title" className="m-0 text-[17px] font-semibold">{KIND_TITLE[kind]}</h2>
          </div>
          <button type="button" className="oc-icon-btn" onClick={onClose} aria-label="关闭新建窗口" title="关闭">
            <X size={16} aria-hidden />
          </button>
        </header>

        <div className="oc-create-boundary">
          {kind === "work-item" ? "明确目标与完成标准 · 创建后进入执行计划 · 最终由人验收" : "项目是目标、工作、知识与资源的长期上下文 · 默认私域"}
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
                  <Field label="成功判据（每行一条）" wide><textarea required rows={3} value={workItem.success} onChange={(event) => setWorkItem({ ...workItem, success: event.target.value })} /></Field>
                  <Field label="约束（可选，每行一条）" wide><textarea rows={2} value={workItem.constraints} onChange={(event) => setWorkItem({ ...workItem, constraints: event.target.value })} /></Field>
                  <GoalChecks goals={activeGoals} selected={workItem.goal_refs.map((ref) => ref.slice("goal://".length))} onChange={(selected) => setWorkItem({ ...workItem, goal_refs: selected.map((slug) => `goal://${slug}`) })} />
                  <details className="oc-create-advanced oc-create-wide">
                    <summary>执行与分类设置（可选）</summary>
                    <div className="oc-create-advanced-grid">
                      <Field label="协调角色"><select value={workItem.coordinator_role_ref} onChange={(event) => setWorkItem({ ...workItem, coordinator_role_ref: event.target.value })}><option value="">无</option>{roles.map((item) => <option key={item.name} value={`agent://${item.name}`}>{item.name} · {item.does}</option>)}</select></Field>
                      <RefChecks
                        label="必须参与的角色"
                        options={roles.map((item) => ({ value: `agent://${item.name}`, label: item.name }))}
                        selected={workItem.required_role_refs}
                        onChange={(requiredRoleRefs) => setWorkItem({
                          ...workItem,
                          required_role_refs: requiredRoleRefs,
                          allowed_role_refs: [...new Set([...workItem.allowed_role_refs, ...requiredRoleRefs])],
                        })}
                      />
                      <RefChecks
                        label="允许参与的角色"
                        options={roles.map((item) => ({ value: `agent://${item.name}`, label: item.name }))}
                        selected={workItem.allowed_role_refs}
                        onChange={(allowedRoleRefs) => setWorkItem({
                          ...workItem,
                          allowed_role_refs: allowedRoleRefs,
                          required_role_refs: workItem.required_role_refs.filter((ref) => allowedRoleRefs.includes(ref)),
                          coordinator_role_ref: workItem.coordinator_role_ref && !allowedRoleRefs.includes(workItem.coordinator_role_ref)
                            ? "" : workItem.coordinator_role_ref,
                        })}
                      />
                      <RefChecks
                        label="优先执行设备"
                        options={hands.map((item) => ({ value: item.ref, label: item.title || item.name }))}
                        selected={workItem.preferred_hand_refs}
                        onChange={(preferredHandRefs) => setWorkItem({
                          ...workItem,
                          preferred_hand_refs: preferredHandRefs,
                          allowed_hand_refs: [...new Set([...workItem.allowed_hand_refs, ...preferredHandRefs])],
                        })}
                      />
                      <RefChecks
                        label="允许执行设备"
                        options={hands.map((item) => ({ value: item.ref, label: item.title || item.name }))}
                        selected={workItem.allowed_hand_refs}
                        onChange={(allowedHandRefs) => setWorkItem({
                          ...workItem,
                          allowed_hand_refs: allowedHandRefs,
                          preferred_hand_refs: workItem.preferred_hand_refs.filter((ref) => allowedHandRefs.includes(ref)),
                        })}
                      />
                      <Field label="执行流程（可选）"><input value={workItem.workflow_ref} onChange={(event) => setWorkItem({ ...workItem, workflow_ref: event.target.value })} placeholder="workflow://release" /></Field>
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
                      <Field label="自由标签（逗号分隔）"><input value={workItem.tags} onChange={(event) => setWorkItem({ ...workItem, tags: event.target.value })} placeholder="例：座舱，验收" /></Field>
                    </div>
                  </details>
                </>
              ) : (
                <>
                  <Field label="项目标识（slug）"><input ref={firstInput} required pattern="[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?" maxLength={64} value={project.slug} onChange={(event) => setProject({ ...project, slug: event.target.value.toLowerCase() })} /></Field>
                  <Field label="名称"><input required maxLength={80} value={project.title} onChange={(event) => setProject({ ...project, title: event.target.value })} /></Field>
                  <Field label="这个项目负责什么" wide><textarea required rows={4} maxLength={20000} value={project.content} onChange={(event) => setProject({ ...project, content: event.target.value })} /></Field>
                  <Field label="归属领域"><select required value={project.area} onChange={(event) => setProject({ ...project, area: event.target.value })}>{activeAreas.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select></Field>
                  <Field label="项目性质"><select value={project.category} onChange={(event) => setProject({ ...project, category: event.target.value as ProjectFormState["category"] })}>{PROJECT_CATEGORY_VALUES.map((value) => <option key={value} value={value}>{CATEGORY_LABELS[value]}</option>)}</select></Field>
                  <Field label="归属职能（可选）"><select value={project.division} onChange={(event) => setProject({ ...project, division: event.target.value })}><option value="">未归属</option>{snapshot.team.divisions.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}</select></Field>
                  <GoalChecks goals={activeGoals} selected={project.goals} onChange={(goals) => setProject({ ...project, goals })} />
                </>
              )}
              <SubmitRow state={state} disabled={kind === "work-item" ? !projects.length : !activeAreas.length} />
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

function RefChecks({ label, options, selected, onChange }: {
  label: string;
  options: Array<{ value: string; label: string }>;
  selected: string[];
  onChange: (values: string[]) => void;
}) {
  return (
    <fieldset className="oc-create-goals oc-create-wide">
      <legend>{label}</legend>
      <div>
        {options.length === 0 && <span style={{ color: "var(--muted)" }}>无可用项</span>}
        {options.map((option) => (
          <label key={option.value}>
            <input type="checkbox" checked={selected.includes(option.value)} onChange={(event) => onChange(event.target.checked ? [...selected, option.value] : selected.filter((value) => value !== option.value))} />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function GoalChecks({ goals, selected, onChange }: {
  goals: CreateOptions["goals"];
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
      <span>{disabled ? "当前数据源没有可用选项" : "确认后创建，并以刷新后的业务状态为准"}</span>
      <button type="submit" className="action-primary oc-btn" disabled={disabled || state.kind === "sending"}>
        {state.kind === "sending" ? "创建中…" : "确认创建"}
      </button>
    </div>
  );
}
