import { useMemo, useState } from "react";
import { Facets, HandTag, KindTag, ReuseBar, SeverityDot } from "./bits";
import { matchResource, matchRole, tally } from "./util";
import { Highlight } from "../Highlight";
import { SortableTh } from "../SortableTh";
import { EmptyState } from "../States";
import {
  ApiError,
  changeTeamRoutine,
  createTeamRoutine,
  decideTeamDraft,
  promoteTeamRun,
  runTeamSkillEvolution,
  submitTeamTaskset,
} from "../../api";
import { useSort, type SortAccessors } from "../../table";
import { useParam } from "../../url";
import type {
  TeamHealthItem,
  TeamOpsRun,
  TeamPortal,
  TeamResource,
  TeamResourceDraft,
  TeamRole,
} from "../../types";
import type { Selection } from "./TeamPortalView";
import { RouteLink } from "../RouteLink";
import { RefLink } from "../RefLink";

/** Column accessors are hoisted to module scope — they're constants, and
 defining them inside a component would create a new object every render,
 dragging down a memo hook depending on them. */
const ROLE_SORT: SortAccessors<TeamRole> = {
  name: (r) => r.name,
  division: (r) => r.division,
  hand: (r) => r.hand,
  resources: (r) => r.resource_count,
};

const RESOURCE_SORT: SortAccessors<TeamResource> = {
  name: (r) => r.name,
  kind: (r) => r.kind,
  consumers: (r) => r.consumers.length,
};

/**
 * The roster lens: who do I have. A table grouped by division, not an
 * organization tree — a tree of dozens of roles in a narrow main area
 * would only be harder to scan, and a manager's real question is "who can
 * do this."
 */
export function RosterLens({
  roster,
  query,
  selected,
  onSelect,
}: {
  roster: TeamRole[];
  query: string;
  selected: Selection;
  onSelect: (s: Selection) => void;
}) {
  const [divisionRaw, setDivisionRaw] = useParam("division");
  const division = divisionRaw || null;
  const [hand, setHand] = useState<string | null>(null);

  const rows = useMemo(
    () =>
      roster
        .filter((r) => matchRole(r, query))
        .filter((r) => !division || r.division === division)
        .filter((r) => !hand || r.hand === hand)
        .sort((a, b) => a.division.localeCompare(b.division) || b.resource_count - a.resource_count),
    [roster, query, division, hand],
  );

  // when no header has been clicked, sorted equals rows — preserving the
  // informative default order above
  const { sorted, state, toggle } = useSort(rows, ROLE_SORT, "sortRoster");

  const maxRes = Math.max(1, ...roster.map((r) => r.resource_count));

  return (
    <div className="grid gap-3">
      <div className="grid gap-1.5">
        <Facets
          label="部门"
          options={tally(roster, (r) => r.division)}
          value={division}
          onChange={(value) => setDivisionRaw(value ?? "")}
        />
        <Facets label="手" options={tally(roster, (r) => r.hand)} value={hand} onChange={setHand} />
      </div>

      <Counted n={rows.length} total={roster.length} unit="角色" />

      <table className="oc-table">
        <thead>
          <tr>
            <SortableTh label="角色" sortKey="name" state={state} onToggle={toggle} />
            <SortableTh label="部门" sortKey="division" state={state} onToggle={toggle} />
            <SortableTh label="手" sortKey="hand" state={state} onToggle={toggle} />
            <SortableTh label="装备" sortKey="resources" state={state} onToggle={toggle} className="w-[120px]" />
            <th scope="col">职责</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr
              key={r.name}
              tabIndex={0}
              aria-selected={selected?.kind === "role" && selected.name === r.name}
              onClick={() => onSelect({ kind: "role", name: r.name })}
              onKeyDown={(e) => e.key === "Enter" && onSelect({ kind: "role", name: r.name })}
            >
              <td className="mono whitespace-nowrap" style={{ color: "var(--ink)" }}>
                {r.is_orchestrator && (
                  <span title="编排器:能拆卡派活" style={{ color: "var(--accent)" }}>
                    ◆{" "}
                  </span>
                )}
                <Highlight text={r.name} query={query} />
              </td>
              <td style={{ color: "var(--muted)" }}>
                <Highlight text={r.division} query={query} />
              </td>
              <td>
                <HandTag hand={r.hand} />
              </td>
              <td>
                <ReuseBar n={r.resource_count} max={maxRes} />
              </td>
              <td style={{ color: "var(--ink-dim)" }}>
                {/* truncation must pair with a tooltip — unable to see the
                    full text with nowhere else to see it means the column
                    might as well not exist. */}
                <span className="oc-clamp" title={r.does}>
                  <Highlight text={r.does} query={query} />
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <Empty />}
    </div>
  );
}

/**
 * The catalog lens: what capability do I have. Resources are first-class,
 * a resource-centric mental model. The consumers field is a reverse
 * dependency — zero consumers means orphaned, and that column is itself a
 * governance signal.
 */
export function CatalogLens({
  resources,
  query,
  selected,
  onSelect,
}: {
  resources: TeamResource[];
  query: string;
  selected: Selection;
  onSelect: (s: Selection) => void;
}) {
  const [kind, setKind] = useState<string | null>(null);
  const [onlyOrphan, setOnlyOrphan] = useState(false);

  const rows = useMemo(
    () =>
      resources
        .filter((r) => matchResource(r, query))
        .filter((r) => !kind || r.kind === kind)
        .filter((r) => !onlyOrphan || r.orphan)
        .sort((a, b) => b.consumers.length - a.consumers.length || a.name.localeCompare(b.name)),
    [resources, query, kind, onlyOrphan],
  );

  const { sorted, state, toggle } = useSort(rows, RESOURCE_SORT, "sortCatalog");

  const maxUse = Math.max(1, ...resources.map((r) => r.consumers.length));
  const orphans = resources.filter((r) => r.orphan).length;

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <Facets label="类别" options={tally(resources, (r) => r.kind)} value={kind} onChange={setKind} />
        {orphans > 0 && (
          <button type="button" className="oc-chip" aria-pressed={onlyOrphan} onClick={() => setOnlyOrphan((v) => !v)}>
            只看孤儿 <span className="mono ml-1 opacity-60">{orphans}</span>
          </button>
        )}
      </div>

      <Counted n={rows.length} total={resources.length} unit="资源" />

      <table className="oc-table">
        <thead>
          <tr>
            <SortableTh label="资源" sortKey="name" state={state} onToggle={toggle} />
            <SortableTh label="类别" sortKey="kind" state={state} onToggle={toggle} className="w-[86px]" />
            <SortableTh
              label="被谁在用"
              sortKey="consumers"
              state={state}
              onToggle={toggle}
              className="w-[120px]"
              title="按复用数排序 —— 升序就是把孤儿顶上来"
            />
            <th scope="col">做什么</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr
              key={`${r.kind}:${r.name}`}
              tabIndex={0}
              aria-selected={selected?.kind === "resource" && selected.name === r.name}
              onClick={() => onSelect({ kind: "resource", name: r.name })}
              onKeyDown={(e) => e.key === "Enter" && onSelect({ kind: "resource", name: r.name })}
            >
              <td className="mono" style={{ color: r.orphan ? "var(--warn)" : "var(--ink)" }}>
                <Highlight text={r.name} query={query} />
              </td>
              <td>
                <KindTag kind={r.kind} />
              </td>
              <td>
                <ReuseBar n={r.consumers.length} max={maxUse} />
              </td>
              <td style={{ color: "var(--ink-dim)" }}>
                <span className="oc-clamp" title={r.does || "未写描述"}>
                  {r.does ? (
                    <Highlight text={r.does} query={query} />
                  ) : (
                    <span style={{ color: "var(--warn)" }}>无描述</span>
                  )}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <Empty />}
    </div>
  );
}

/**
 * The health lens, the team channel's sole source of exceptions. Every
 * finding carries what to do about it, never a bare count — a number with
 * no clear next action is just another monitoring wall.
 */
export function HealthLens({ health, onSelect }: { health: TeamHealthItem[]; onSelect: (s: Selection) => void }) {
  if (health.length === 0) {
    return (
      <EmptyState
        tone="good"
        title="体检无异常"
        hint="没有孤儿资源,也没有描述太薄的角色"
      />
    );
  }

  return (
    <div className="grid gap-2">
      {health.map((h) => (
        <button
          key={`${h.kind}:${h.name}`}
          type="button"
          onClick={() => onSelect({ kind: h.kind === "orphan" ? "resource" : "role", name: h.name })}
          className="oc-surface flex items-start gap-2.5 px-3 py-2.5 text-left"
        >
          <span className="mt-1.5">
            <SeverityDot severity={h.severity} />
          </span>
          <span className="min-w-0">
            <span className="mono block" style={{ color: "var(--ink)" }}>
              {h.name}
            </span>
            <span className="block text-xs" style={{ color: "var(--muted)" }}>
              {h.detail}
            </span>
          </span>
        </button>
      ))}
    </div>
  );
}

/** Proposals and structural findings are one governance queue, not two
 * navigation destinations. The split remains visible inside the page so a
 * founder can distinguish "decide" from "clean up" without losing context. */
export function GovernanceLens({ drafts, health, onSelect }: {
  drafts: TeamResourceDraft[];
  health: TeamHealthItem[];
  onSelect: (s: Selection) => void;
}) {
  return (
    <div className="grid gap-6">
      <section className="grid gap-2.5" aria-labelledby="team-drafts-title">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 id="team-drafts-title" className="m-0 text-sm font-semibold" style={{ color: "var(--ink)" }}>候选与晋级</h2>
            <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>/learn 产生可审提案；批准只授权后续 PR/apply。</p>
          </div>
          <span className="oc-tag mono">{drafts.length} pending</span>
        </div>
        <DraftsLens drafts={drafts} />
      </section>
      <section className="grid gap-2.5" aria-labelledby="team-health-title">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 id="team-health-title" className="m-0 text-sm font-semibold" style={{ color: "var(--ink)" }}>结构体检</h2>
            <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>孤儿能力和过薄职责会削弱发现与路由质量。</p>
          </div>
          <span className="oc-tag mono">{health.length} findings</span>
        </div>
        <HealthLens health={health} onSelect={onSelect} />
      </section>
    </div>
  );
}

/** Evidence enters the system here. A taskset has to be explicitly reviewed
 * before either a human run or a provider-native cron routine can consume it. */
export function BuildLens({ portal }: { portal: TeamPortal }) {
  const ops = portal.ops;
  const skills = portal.resources.filter((resource) => resource.kind === "skill");
  const initialSkill = skills[0]?.name ?? "";
  const [skill, setSkill] = useState(initialSkill);
  const [tasksetId, setTasksetId] = useState(
    ops?.tasksets.find((item) => item.reviewed && item.skill === initialSkill)?.taskset_id ?? "",
  );
  const [backend, setBackend] = useState("mock");
  const [tasks, setTasks] = useState<Array<Record<string, unknown>>>([]);
  const [fileName, setFileName] = useState("");
  const [reviewed, setReviewed] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  if (!ops) return <OpsUnavailable />;
  const provider = ops.providers.find((item) => item.name === "skillopt-sleep");
  const reviewedTasksets = ops.tasksets.filter((item) => item.reviewed && (!skill || item.skill === skill));

  const importTasks = async (file: File | undefined) => {
    setMessage(null);
    setReviewed(false);
    setTasks([]);
    setFileName(file?.name ?? "");
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text()) as unknown;
      const rows = Array.isArray(parsed)
        ? parsed
        : parsed && typeof parsed === "object" && Array.isArray((parsed as { tasks?: unknown }).tasks)
          ? (parsed as { tasks: Array<Record<string, unknown>> }).tasks
          : null;
      if (!rows || rows.some((row) => !row || typeof row !== "object" || Array.isArray(row))) {
        throw new Error("文件必须是任务对象数组，或包含 tasks 数组的对象");
      }
      setTasks(rows as Array<Record<string, unknown>>);
      setMessage(`已读取 ${rows.length} 条任务；确认脱敏后才能入库。`);
    } catch (error) {
      setMessage(`无法读取任务集：${error instanceof Error ? error.message : String(error)}`);
    }
  };

  const submit = async () => {
    setBusy("taskset");
    setMessage(null);
    try {
      await submitTeamTaskset({ skill, tasks, reviewed, note: `Cockpit import: ${fileName}` });
      setMessage("任务集已作为已审核证据保存。正在刷新…");
      window.setTimeout(() => window.location.reload(), 450);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : String(error));
    } finally {
      setBusy(null);
    }
  };

  const run = async (dryRun: boolean) => {
    setBusy(dryRun ? "dry" : "run");
    setMessage(null);
    try {
      await runTeamSkillEvolution({ skill, taskset_id: tasksetId, backend, dry_run: dryRun });
      setMessage(dryRun ? "预演已完成；结果已进入运行记录。" : "优化已完成；若候选通过门禁，会进入审核页。正在刷新…");
      window.setTimeout(() => window.location.reload(), 650);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : String(error));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="oc-ops-layout">
      <section className="oc-surface oc-ops-card" aria-labelledby="team-build-run-title">
        <OpsHeading eyebrow="Skill production" title="发起一次能力优化" id="team-build-run-title"
          hint="SkillOpt-Sleep 只在隔离区生成候选，不会直接改动 Team。" />
        <div className="oc-ops-form">
          <Field label="目标 Skill">
            <select value={skill} onChange={(event) => { setSkill(event.target.value); setTasksetId(""); }}>
              {skills.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}
            </select>
          </Field>
          <Field label="已审核任务集">
            <select value={tasksetId} onChange={(event) => setTasksetId(event.target.value)}>
              <option value="">选择任务集</option>
              {reviewedTasksets.map((item) => <option key={item.taskset_id} value={item.taskset_id}>
                {item.taskset_id} · {item.task_count} tasks
              </option>)}
            </select>
          </Field>
          <Field label="评测后端">
            <select value={backend} onChange={(event) => setBackend(event.target.value)}>
              <option value="mock">mock · 链路验证</option>
              <option value="codex">codex · 真实评测</option>
            </select>
          </Field>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="oc-btn" disabled={busy !== null || !skill || !tasksetId}
            onClick={() => void run(true)}>{busy === "dry" ? "预演中…" : "先预演"}</button>
          <button type="button" className="oc-btn action-primary" disabled={busy !== null || !skill || !tasksetId}
            onClick={() => void run(false)}>{busy === "run" ? "优化中…" : "开始优化"}</button>
        </div>
      </section>

      <section className="oc-surface oc-ops-card" aria-labelledby="team-evidence-title">
        <OpsHeading eyebrow="Evidence intake" title="导入评测任务" id="team-evidence-title"
          hint="原始 session 先在外部整理为 JSON；这里只接收经过人工检查的任务集。" />
        <div className="oc-ops-form">
          <Field label="归属 Skill">
            <select value={skill} onChange={(event) => setSkill(event.target.value)}>
              {skills.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}
            </select>
          </Field>
          <Field label="任务集 JSON">
            <input type="file" accept="application/json,.json" onChange={(event) => void importTasks(event.target.files?.[0])} />
          </Field>
        </div>
        <label className="oc-ops-check">
          <input type="checkbox" checked={reviewed} onChange={(event) => setReviewed(event.target.checked)} />
          <span>我已检查任务内容与敏感信息，允许它进入 Team 评测证据库</span>
        </label>
        <button type="button" className="oc-btn" disabled={busy !== null || !skill || tasks.length === 0 || !reviewed}
          onClick={() => void submit()}>{busy === "taskset" ? "保存中…" : `保存任务集${tasks.length ? ` · ${tasks.length}` : ""}`}</button>
      </section>

      <aside className="oc-surface oc-ops-card oc-ops-status" aria-label="优化 Provider 状态">
        <OpsHeading eyebrow="Provider" title="SkillOpt-Sleep" hint="外部能力通过受限 MCP 接入。" />
        <OpsDefinition label="状态" value={provider?.status ?? "unavailable"} />
        <OpsDefinition label="权限上限" value={provider?.authority_ceiling ?? "propose"} />
        <OpsDefinition label="直接采纳" value={provider?.adopt_exposed ? "已暴露" : "未暴露"} />
        <OpsDefinition label="调度" value={provider?.scheduler ?? "provider-native cron"} />
      </aside>
      {message && <OpsMessage message={message} />}
    </div>
  );
}

/** Accepted provider candidates join the existing Team draft review queue.
 * Promotion is a separate human action and still does not apply declarations. */
export function ReviewLens({ portal, onSelect }: { portal: TeamPortal; onSelect: (s: Selection) => void }) {
  const candidates = (portal.ops?.runs ?? []).filter((run) => run.accepted && run.has_proposal && !run.draft_id);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const promote = async (run: TeamOpsRun) => {
    setBusy(run.run_id);
    setMessage(null);
    try {
      await promoteTeamRun(run.run_id, "Cockpit 人工送审");
      setMessage("候选已转成待审 Team draft；尚未应用到 Contexture 声明。正在刷新…");
      window.setTimeout(() => window.location.reload(), 450);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : String(error));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="grid gap-6">
      <section className="grid gap-2.5" aria-labelledby="team-provider-candidates-title">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <OpsHeading eyebrow="Provider candidates" title="机器候选" id="team-provider-candidates-title"
            hint="通过 SkillOpt 门禁的候选先停在这里，由人决定是否送入 Team 审核。" />
          <span className="oc-tag mono">{candidates.length} candidates</span>
        </div>
        {message && <OpsMessage message={message} />}
        {candidates.length === 0
          ? <EmptyState tone="good" title="没有待送审候选" hint="新的优化候选会保留运行证据后出现在这里。" />
          : <div className="grid gap-2.5">{candidates.map((run) => (
              <article key={run.run_id} className="oc-surface oc-ops-candidate">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <KindTag kind="skill" />
                    <span className="mono text-xs" style={{ color: "var(--muted)" }}>{run.provider}</span>
                  </div>
                  <h3 className="mt-1 text-sm font-semibold" style={{ color: "var(--ink)" }}>{run.skill}</h3>
                  <p className="mt-1 text-xs" style={{ color: "var(--muted)" }}>
                    baseline {formatScore(run.baseline)} → candidate {formatScore(run.candidate)} · {run.gate_action ?? "accepted"}
                  </p>
                </div>
                <button type="button" className="oc-btn" disabled={busy !== null}
                  onClick={() => void promote(run)}>{busy === run.run_id ? "送审中…" : "送入审核"}</button>
              </article>
            ))}</div>}
      </section>
      <GovernanceLens drafts={portal.drafts ?? []} health={portal.health} onSelect={onSelect} />
    </div>
  );
}

/** Runtime ownership is projected here, while actual triggering remains in
 * the provider's own cron implementation. */
export function RunLens({ portal }: { portal: TeamPortal }) {
  const ops = portal.ops;
  const skills = portal.resources.filter((resource) => resource.kind === "skill");
  const initialSkill = skills[0]?.name ?? "";
  const [name, setName] = useState("");
  const [skill, setSkill] = useState(initialSkill);
  const [tasksetId, setTasksetId] = useState(
    ops?.tasksets.find((item) => item.reviewed && item.skill === initialSkill)?.taskset_id ?? "",
  );
  const [time, setTime] = useState("02:00");
  const [backend, setBackend] = useState("mock");
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  if (!ops) return <OpsUnavailable />;
  const provider = ops.providers.find((item) => item.name === "skillopt-sleep");
  const reviewedTasksets = ops.tasksets.filter((item) => item.reviewed && (!skill || item.skill === skill));

  const create = async () => {
    const [hour, minute] = time.split(":").map(Number);
    setBusy("create");
    setMessage(null);
    try {
      await createTeamRoutine({ name, skill, taskset_id: tasksetId, hour, minute, backend });
      setMessage("日程已交给 SkillOpt-Sleep 自带 cron；OC 只记录治理归属。正在刷新…");
      window.setTimeout(() => window.location.reload(), 450);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : String(error));
    } finally {
      setBusy(null);
    }
  };

  const change = async (routineId: string, action: "disable" | "restore" | "run") => {
    setBusy(`${action}:${routineId}`);
    setMessage(null);
    try {
      await changeTeamRoutine(routineId, action);
      setMessage(action === "run" ? "已立即触发一次隔离运行。正在刷新…" : "日程状态已同步到 Provider cron。正在刷新…");
      window.setTimeout(() => window.location.reload(), 450);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : String(error));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="oc-ops-layout">
      <section className="oc-surface oc-ops-card" aria-labelledby="team-routines-title">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <OpsHeading eyebrow="Provider-native cron" title="后台日程" id="team-routines-title"
            hint="当前上游只支持每日时分；停用与恢复直接操作 SkillOpt-Sleep 的 cron。" />
          <span className="oc-tag mono">{ops.stats.active_routines} active</span>
        </div>
        {!provider?.scheduler_available && (
          <div className="oc-ops-warning" role="status">当前部署环境没有可用的系统 cron，不能创建或恢复日程。</div>
        )}
        {ops.routines.length === 0
          ? <EmptyState title="还没有后台日程" hint="先准备已审核任务集，再让 Provider 定时生成候选。" />
          : <div className="grid gap-2">{ops.routines.map((routine) => (
              <article key={routine.routine_id} className="oc-ops-routine">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <strong className="text-sm" style={{ color: "var(--ink)" }}>{routine.name}</strong>
                    <span className="oc-tag mono">{routine.status}</span>
                  </div>
                  <p className="mt-1 text-xs" style={{ color: "var(--muted)" }}>
                    {routine.skill} · daily {pad(routine.schedule.hour)}:{pad(routine.schedule.minute)} · {routine.backend}
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <button type="button" className="oc-btn" disabled={busy !== null}
                    onClick={() => void change(routine.routine_id, "run")}>立即运行</button>
                  <button type="button" className="oc-btn" disabled={busy !== null || (!provider?.scheduler_available && routine.status !== "active")}
                    onClick={() => void change(routine.routine_id, routine.status === "active" ? "disable" : "restore")}>
                    {routine.status === "active" ? "停用" : "恢复"}
                  </button>
                </div>
              </article>
            ))}</div>}
      </section>

      <section className="oc-surface oc-ops-card" aria-labelledby="team-new-routine-title">
        <OpsHeading eyebrow="New routine" title="创建每日优化" id="team-new-routine-title"
          hint="OC 校验权限和证据，实际触发由 Provider 自带 cron 完成。" />
        <div className="oc-ops-form">
          <Field label="日程名称"><input value={name} maxLength={80} onChange={(event) => setName(event.target.value)} placeholder="例如：夜间复盘 coding-style" /></Field>
          <Field label="每日时间"><input type="time" value={time} onChange={(event) => setTime(event.target.value)} /></Field>
          <Field label="目标 Skill">
            <select value={skill} onChange={(event) => { setSkill(event.target.value); setTasksetId(""); }}>
              {skills.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}
            </select>
          </Field>
          <Field label="已审核任务集">
            <select value={tasksetId} onChange={(event) => setTasksetId(event.target.value)}>
              <option value="">选择任务集</option>
              {reviewedTasksets.map((item) => <option key={item.taskset_id} value={item.taskset_id}>{item.taskset_id}</option>)}
            </select>
          </Field>
          <Field label="评测后端">
            <select value={backend} onChange={(event) => setBackend(event.target.value)}>
              <option value="mock">mock · 链路验证</option>
              <option value="codex">codex · 真实评测</option>
            </select>
          </Field>
        </div>
        <button type="button" className="oc-btn action-primary"
          disabled={busy !== null || !provider?.scheduler_available || !name.trim() || !skill || !tasksetId}
          onClick={() => void create()}>{busy === "create" ? "创建中…" : "创建日程"}</button>
      </section>

      <section className="oc-surface oc-ops-card oc-ops-wide" aria-labelledby="team-runs-title">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <OpsHeading eyebrow="Receipts" title="最近运行" id="team-runs-title" hint="人工运行和 cron 运行使用同一种回执。" />
          <span className="oc-tag mono">{ops.runs.length} runs</span>
        </div>
        {ops.runs.length === 0
          ? <EmptyState title="还没有运行记录" hint="一次预演也会留下可审计回执。" />
          : <div className="oc-ops-run-list">{ops.runs.slice(0, 12).map((run) => (
              <div key={run.run_id} className="oc-ops-run-row">
                <span className={`oc-ops-run-mark ${run.accepted ? "is-accepted" : ""}`} aria-hidden="true" />
                <span className="mono truncate" title={run.skill}>{run.skill}</span>
                <span style={{ color: "var(--muted)" }}>{run.routine_id ? "cron" : "manual"}</span>
                <span className="mono" style={{ color: "var(--muted)" }}>{run.status}</span>
                <span className="mono text-right" style={{ color: "var(--ink-dim)" }}>
                  {formatScore(run.baseline)} → {formatScore(run.candidate)}
                </span>
              </div>
            ))}</div>}
      </section>
      {message && <OpsMessage message={message} />}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="oc-ops-field"><span>{label}</span>{children}</label>;
}

function OpsHeading({ eyebrow, title, hint, id }: { eyebrow: string; title: string; hint: string; id?: string }) {
  return <div className="min-w-0">
    <p className="oc-eyebrow m-0">{eyebrow}</p>
    <h2 id={id} className="m-0 mt-1 text-sm font-semibold" style={{ color: "var(--ink)" }}>{title}</h2>
    <p className="m-0 mt-1 text-xs leading-5" style={{ color: "var(--muted)" }}>{hint}</p>
  </div>;
}

function OpsDefinition({ label, value }: { label: string; value: string }) {
  return <div className="oc-ops-definition"><span>{label}</span><strong className="mono">{value}</strong></div>;
}

function OpsMessage({ message }: { message: string }) {
  return <div className="oc-surface oc-ops-message" role="status">{message}</div>;
}

function OpsUnavailable() {
  return <EmptyState title="Team Ops 暂不可用" hint="运营读模型不可达；能力全景仍可正常浏览。" />;
}

function formatScore(value: number | null | undefined) {
  return typeof value === "number" ? value.toFixed(3) : "—";
}

function pad(value: number) {
  return String(value).padStart(2, "0");
}

export function DraftsLens({ drafts }: { drafts: TeamResourceDraft[] }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const decide = async (draft: TeamResourceDraft, decision: "approve" | "dismiss") => {
    setBusy(`${decision}:${draft.draft_id}`);
    setMessage(null);
    try {
      await decideTeamDraft(draft.draft_id, decision);
      setMessage(decision === "approve" ? "已批准；进入 Team 声明仍需 PR/apply。" : "已驳回。");
      window.setTimeout(() => window.location.reload(), 450);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : String(error));
    } finally {
      setBusy(null);
    }
  };

  if (drafts.length === 0) {
    return <EmptyState tone="good" title="没有待审学习项" hint="/learn 产生的 Team draft 会先来到治理页；批准后仍需 PR/apply。" />;
  }

  return (
    <div className="grid gap-2.5">
      {message && <div className="oc-surface px-3 py-2 text-xs" style={{ color: "var(--muted)" }}>{message}</div>}
      {drafts.map((d) => (
        <article key={d.draft_id} className="oc-surface grid gap-2.5 px-3 py-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <KindTag kind={d.kind} />
                <span className="mono text-xs" style={{ color: "var(--muted)" }}>{d.source || "draft"}</span>
                {d.role && <RouteLink className="oc-chip" route={{
                  v: "map", kind: "team", obj: `role:${d.role}`,
                }} title="查看候选项关联角色">{d.role} →</RouteLink>}
                {d.project && <RouteLink className="oc-chip" route={{
                  v: "map", kind: "projects", obj: `project:${d.project}`,
                }} title="查看候选项来源项目">{d.project} →</RouteLink>}
              </div>
              <h3 className="mt-1 text-sm font-semibold" style={{ color: "var(--ink)" }}>{d.title}</h3>
            </div>
            <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{d.draft_id}</span>
          </div>

          {d.reason && <p className="text-xs leading-5" style={{ color: "var(--ink-dim)" }}>{d.reason}</p>}
          {d.effect && <p className="text-xs leading-5" style={{ color: "var(--muted)" }}>影响: {d.effect}</p>}

          {d.targets.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {d.targets.map((t, i) => t.object_ref
                ? <RefLink key={`${d.draft_id}:target:${i}`} refItem={{ label: t.object_ref, href: t.object_ref }} />
                : <span key={`${d.draft_id}:target:${i}`} className="oc-chip mono">{t.path || t.layer}</span>)}
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="oc-btn"
              disabled={busy !== null || d.kind === "team_suggestion"}
              title={d.kind === "team_suggestion" ? "治理建议需要先展开成具体 draft" : "批准只授权后续 PR/apply，不直接改 Team 声明"}
              onClick={() => void decide(d, "approve")}
            >
              {busy === `approve:${d.draft_id}` ? "晋级中…" : "批准晋级"}
            </button>
            <button
              type="button"
              className="oc-btn"
              disabled={busy !== null}
              onClick={() => void decide(d, "dismiss")}
            >
              {busy === `dismiss:${d.draft_id}` ? "处理中…" : "驳回"}
            </button>
          </div>
        </article>
      ))}
    </div>
  );
}

function Counted({ n, total, unit }: { n: number; total: number; unit: string }) {
  return (
    <small style={{ color: "var(--muted)" }}>
      {n === total ? `${total} ${unit}` : `${n} / ${total} ${unit}`}
    </small>
  );
}

function Empty() {
  return <EmptyState title="没有匹配的条目" hint="试试清掉上方的面筛选,或把搜索词改短一点" />;
}
