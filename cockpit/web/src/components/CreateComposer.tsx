import { useEffect, useRef, useState } from "react";
import { Check, X } from "lucide-react";
import { PROJECT_CATEGORY_VALUES, type ProjectCreateRequest } from "../../../contract/creation";
import type { CreateOptions } from "../../../contract/experience";
import { createProject } from "../api";
import { useModalFocus } from "../modal-focus";

export type CreationKind = "project";
type SubmitState =
  | { kind: "idle" }
  | { kind: "sending" }
  | { kind: "sent"; label: string }
  | { kind: "error"; message: string };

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
  os: "OC 系统", venture: "对外产品", knowledge: "知识",
  growth: "个人成长", ops: "运营", lab: "实验",
};

function defaults(page: CreateOptions): ProjectFormState {
  return {
    slug: "", title: "", content: "",
    area: page.areas.find((area) => area.status === "active")?.slug ?? "",
    goals: [], category: "lab", division: "",
  };
}

function requestOf(form: ProjectFormState): ProjectCreateRequest {
  if (!form.slug.trim() || !form.title.trim() || !form.content.trim() || !form.area) {
    throw new Error("项目标识、名称、职责和归属领域均为必填");
  }
  return {
    slug: form.slug.trim(), title: form.title.trim(), content: form.content.trim(),
    area: form.area, category: form.category as ProjectCreateRequest["category"],
    goals: form.goals, ...(form.division ? { division: form.division } : {}),
  };
}

export function CreateComposer({
  open, page, onClose, onCreated,
}: {
  open: boolean;
  kind: CreationKind;
  page: CreateOptions;
  onClose: () => void;
  onCreated: (kind: CreationKind, id: string) => void;
  creatorSource: "founder" | "partner";
}) {
  const [project, setProject] = useState<ProjectFormState>(() => defaults(page));
  const [state, setState] = useState<SubmitState>({ kind: "idle" });
  const firstInput = useRef<HTMLInputElement>(null);
  const dialogRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (open) {
      setProject(defaults(page));
      setState({ kind: "idle" });
    }
  }, [open, page]);
  useModalFocus(open, dialogRef, onClose, firstInput);
  if (!open) return null;

  const activeAreas = page.areas.filter((area) => area.status === "active");
  const activeGoals = page.goals.filter((goal) => goal.status === "active");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setState({ kind: "sending" });
    try {
      const request = requestOf(project);
      await createProject(request);
      setState({ kind: "sent", label: `项目 ${request.slug}` });
      onCreated("project", request.slug);
    } catch (error) {
      setState({ kind: "error", message: error instanceof Error ? error.message : String(error) });
    }
  }

  return (
    <div className="oc-create-overlay" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="create-title" className="oc-create-dialog">
        <header className="oc-create-head">
          <div><span className="oc-eyebrow">创建提案</span><h2 id="create-title">新建项目</h2></div>
          <button type="button" className="oc-icon-btn" onClick={onClose} aria-label="关闭新建窗口">
            <X size={16} aria-hidden />
          </button>
        </header>
        <div className="oc-create-boundary">项目是目标、Task、知识与资源的长期上下文 · 默认私域</div>
        <div className="oc-create-body">
          {state.kind === "sent" ? (
            <div className="grid justify-items-start gap-3 py-6">
              <span className="oc-create-success"><Check size={16} aria-hidden /></span>
              <strong>{state.label} 已创建</strong>
              <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
                到实际项目目录运行 <span className="mono">/project bind {project.slug}</span> 完成绑定。
              </p>
              <button type="button" className="oc-btn" onClick={onClose}>完成</button>
            </div>
          ) : (
            <form className="oc-create-form" onSubmit={submit}>
              <Field label="项目标识（slug）"><input ref={firstInput} required pattern="[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?" maxLength={64} value={project.slug} onChange={(event) => setProject({ ...project, slug: event.target.value.toLowerCase() })} /></Field>
              <Field label="名称"><input required maxLength={80} value={project.title} onChange={(event) => setProject({ ...project, title: event.target.value })} /></Field>
              <Field label="这个项目负责什么" wide><textarea required rows={4} maxLength={20000} value={project.content} onChange={(event) => setProject({ ...project, content: event.target.value })} /></Field>
              <Field label="归属领域"><select required value={project.area} onChange={(event) => setProject({ ...project, area: event.target.value })}>{activeAreas.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select></Field>
              <Field label="项目性质"><select value={project.category} onChange={(event) => setProject({ ...project, category: event.target.value })}>{PROJECT_CATEGORY_VALUES.map((value) => <option key={value} value={value}>{CATEGORY_LABELS[value]}</option>)}</select></Field>
              <Field label="归属职能（可选）"><select value={project.division} onChange={(event) => setProject({ ...project, division: event.target.value })}><option value="">未归属</option>{page.team.divisions.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}</select></Field>
              <GoalChecks goals={activeGoals} selected={project.goals} onChange={(goals) => setProject({ ...project, goals })} />
              <SubmitRow state={state} disabled={!activeAreas.length} />
            </form>
          )}
          {state.kind === "error" && <p role="alert" style={{ color: "var(--warn)" }}>{state.message}</p>}
        </div>
      </section>
    </div>
  );
}

function Field({ label, wide = false, children }: { label: string; wide?: boolean; children: React.ReactNode }) {
  return <label className={wide ? "oc-create-field oc-create-wide" : "oc-create-field"}><span>{label}</span>{children}</label>;
}

function GoalChecks({ goals, selected, onChange }: {
  goals: CreateOptions["goals"]; selected: string[]; onChange: (values: string[]) => void;
}) {
  if (!goals.length) return null;
  return (
    <fieldset className="oc-create-goals oc-create-wide">
      <legend>服务目标（可选）</legend>
      <div>{goals.map((goal) => (
        <label key={goal.slug}>
          <input type="checkbox" checked={selected.includes(goal.slug)}
            onChange={(event) => onChange(event.target.checked
              ? [...selected, goal.slug] : selected.filter((value) => value !== goal.slug))} />
          <span>{goal.title}</span>
        </label>
      ))}</div>
    </fieldset>
  );
}

function SubmitRow({ state, disabled }: { state: SubmitState; disabled: boolean }) {
  return (
    <div className="oc-create-actions oc-create-wide">
      <button type="submit" className="oc-btn action-primary" disabled={disabled || state.kind === "sending"}>
        {state.kind === "sending" ? "正在创建…" : "创建项目"}
      </button>
    </div>
  );
}
