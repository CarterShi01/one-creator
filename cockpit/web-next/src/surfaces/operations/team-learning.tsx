import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import type { TeamLearningRecommendation } from "@oc/contract/team-acquisition";
import { acquisitionApi, acquisitionKeys } from "@/query";
import { errorText } from "./team-shared";
import "./team-learning.css";

const weekdays = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];

function cadenceText(task: { cadence: { kind: string; hour: number; minute: number; weekday: number }; timezone?: string }): string {
  const at = `${String(task.cadence.hour).padStart(2, "0")}:${String(task.cadence.minute).padStart(2, "0")}`;
  const schedule = task.cadence.kind === "daily" ? `每天 ${at}` : `每${weekdays[task.cadence.weekday] ?? "周一"} ${at}`;
  return `${schedule} · ${task.timezone ?? "Asia/Shanghai"}`;
}

export function LearningTasks() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: acquisitionKeys.learning, queryFn: ({ signal }) => acquisitionApi.learning(signal) });
  const [title, setTitle] = useState("");
  const [objective, setObjective] = useState("");
  const [cadence, setCadence] = useState<"daily" | "weekly">("weekly");
  const [time, setTime] = useState("03:00");
  const [weekday, setWeekday] = useState(1);
  const [authorization, setAuthorization] = useState("");
  const [authorized, setAuthorized] = useState(false);
  const mutation = useMutation({
    mutationFn: (input: { run: () => Promise<unknown> }) => input.run(),
    onSuccess: async () => { setTitle(""); setObjective(""); setAuthorization(""); setAuthorized(false); await client.invalidateQueries({ queryKey: acquisitionKeys.learning }); },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const [hour = 0, minute = 0] = time.split(":").map(Number);
    mutation.mutate({ run: () => acquisitionApi.createLearningTask({ title, objective, cadence, hour, minute, weekday, authorization }) });
  };
  const control = (task_id: string, action: "run" | "pause" | "resume") =>
    mutation.mutate({ run: () => acquisitionApi.controlLearningTask(task_id, action) });
  if (query.isPending) return <section className="oc-learning-state" aria-busy="true">正在读取后台学习任务…</section>;
  if (query.isError) return <section className="oc-learning-state" role="alert">{errorText(query.error)} <button type="button" onClick={() => void query.refetch()}>重试</button></section>;
  const data = query.data;
  const pending = data.recommendations.filter((item) => item.status === "pending" || item.status === "later").length;
  const schedulerReady = data.scheduler.status === "configured";
  return <section className="oc-learning" aria-labelledby="learning-title">
    <header><div><span>SESSION SIGNAL → RECOMMENDATION</span><h3 id="learning-title">历史 Session 学习</h3><p>按日或按周读取已授权的对话 Session 增量，提炼成推荐；推荐不会自动创建 Draft 或修改 Team。</p></div><strong>{pending} 待判断</strong></header>
    <div className="oc-learning-provider" data-ready={schedulerReady || undefined}><span>{data.scheduler.name}</span><strong>{schedulerReady ? "独立 Team Hermes · 定时已就绪" : "定时不可用"}</strong><small>同一 Hermes 安装，独立 Home、凭据、Session 与工作区；按计划唤醒，最大并行 1。</small></div>
    <div className="oc-learning-grid">
      <section className="oc-learning-list"><h4>学习任务 · {data.tasks.length}</h4>{data.tasks.length ? data.tasks.map((task) => <article key={task.task_id}>
        <header><span data-status={task.status}>{task.status === "active" ? "运行中" : "已暂停"}</span><code>{task.task_id}</code></header><h4>{task.title}</h4><p>{task.objective}</p><small>{cadenceText(task)} · 来源：聊天 Tab 历史 Session</small><small>下次运行：{task.provider_next_run_at || "等待 Provider 更新"}</small><footer><button type="button" disabled={mutation.isPending || task.status !== "active"} onClick={() => control(task.task_id, "run")}>立即学习</button><button type="button" disabled={mutation.isPending} onClick={() => control(task.task_id, task.status === "active" ? "pause" : "resume")}>{task.status === "active" ? "暂停" : "恢复"}</button></footer>
      </article>) : <p className="oc-learning-empty">还没有 Session 学习任务。</p>}</section>
      <form onSubmit={submit}><h4>创建 Session 学习任务</h4><label>任务名称<input required maxLength={120} value={title} onChange={(event) => setTitle(event.target.value)} placeholder="例如：每周发现重复的研究工作" /></label><label>学习目标<textarea required rows={4} maxLength={2000} value={objective} onChange={(event) => setObjective(event.target.value)} placeholder="要从历史聊天中识别哪些能力缺口、可复用方法或失效绑定？" /></label><div><label>频率<select value={cadence} onChange={(event) => setCadence(event.target.value as "daily" | "weekly")}><option value="weekly">每周</option><option value="daily">每天</option></select></label>{cadence === "weekly" ? <label>星期<select value={weekday} onChange={(event) => setWeekday(Number(event.target.value))}>{weekdays.map((label, index) => <option value={index} key={label}>{label}</option>)}</select></label> : null}<label>时间<input type="time" value={time} onChange={(event) => setTime(event.target.value)} /></label></div><label>持续授权说明<textarea required rows={3} maxLength={1000} value={authorization} onChange={(event) => setAuthorization(event.target.value)} placeholder="说明允许分析的 Session 范围和目的" /></label><label className="oc-learning-consent"><input type="checkbox" checked={authorized} onChange={(event) => setAuthorized(event.target.checked)} /><span>我授权该任务持续读取本人聊天 Tab 的历史 Session 增量，用于上述 Team 学习目标。</span></label><button className="is-primary" disabled={!schedulerReady || mutation.isPending || !authorized || !title.trim() || !objective.trim() || !authorization.trim()}>创建任务</button>{!schedulerReady ? <p role="status">配置独立 Team Hermes 后才能建立定时任务。</p> : null}</form>
    </div>{mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}
  </section>;
}

export function LearningRecommendations({ onNavigate }: { readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const query = useQuery({ queryKey: acquisitionKeys.learning, queryFn: ({ signal }) => acquisitionApi.learning(signal) });
  const [selection, setSelection] = useState<{ item: TeamLearningRecommendation; action: "build" | "dismiss" | "later" } | null>(null);
  const [reason, setReason] = useState("");
  const mutation = useMutation({
    mutationFn: () => selection ? acquisitionApi.decideLearningRecommendation(selection.item.recommendation_id, selection.action, reason) : Promise.reject(new Error("没有选择推荐")),
    onSuccess: async (result) => { await client.invalidateQueries({ queryKey: acquisitionKeys.learning }); setSelection(null); setReason(""); if (result.recommendation.construction_id) onNavigate(`/cockpit?v=map&kind=team&team_area=build&team_task=${encodeURIComponent(result.recommendation.construction_id)}`); },
  });
  if (query.isPending) return <section className="oc-learning-review" aria-busy="true">正在读取 Session 学习推荐…</section>;
  if (query.isError) return <section className="oc-learning-review" role="alert">{errorText(query.error)}</section>;
  const rows = query.data.recommendations.filter((item) => item.status === "pending" || item.status === "later");
  const choose = (item: TeamLearningRecommendation, action: "build" | "dismiss" | "later") => { setSelection({ item, action }); setReason(""); };
  return <section className="oc-learning-review" aria-labelledby="learning-review-title"><header><div><span>00 · LEARNING RECOMMENDATIONS</span><h3 id="learning-review-title">Session 学习推荐</h3></div><strong>{rows.length}</strong></header><p>先判断这件事是否值得做；选择“进入能力建设”后才产生建设记录，仍未形成待批 Draft。</p>{selection ? <form onSubmit={(event) => { event.preventDefault(); mutation.mutate(); }} className="oc-learning-decision"><strong>{selection.item.title}</strong><label>判断理由<textarea autoFocus required maxLength={2000} rows={3} value={reason} onChange={(event) => setReason(event.target.value)} /></label><footer><button type="button" onClick={() => setSelection(null)}>取消</button><button className="is-primary" disabled={mutation.isPending || !reason.trim()}>{selection.action === "build" ? "确认进入能力建设" : selection.action === "dismiss" ? "确认忽略" : "确认稍后处理"}</button></footer></form> : null}<div className="oc-learning-recommendations">{rows.length ? rows.map((item) => <article key={item.recommendation_id}><header><span>{item.status === "later" ? "稍后处理" : "待判断"} · {item.target_ref}</span><code>{item.recommendation_id}</code></header><h4>{item.title}</h4><p>{item.rationale}</p><small>证据 Session：{item.evidence_refs.join(" · ") || "未标注"}</small><footer><button type="button" onClick={() => choose(item, "build")}>进入能力建设</button><button type="button" onClick={() => choose(item, "later")}>稍后</button><button type="button" onClick={() => choose(item, "dismiss")}>忽略</button></footer></article>) : <p className="oc-learning-empty">没有待判断的 Session 学习推荐。</p>}</div>{mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}</section>;
}
