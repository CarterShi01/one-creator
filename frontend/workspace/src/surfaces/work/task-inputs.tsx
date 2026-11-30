import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ProjectTask, TaskInputBinding } from "@oc/contract/task";
import { invalidateAfterReceipt, queryKeys, reconcileWorkTaskReceipt, workApi } from "@/query";

function message(error: unknown): string {
  return error instanceof Error ? error.message : "操作没有完成，请重读任务后再试。";
}

function sourceName(ref: string): string {
  return ref.split("/").at(-1)?.replace(/\.md$/i, "") || ref;
}

const REASONS: Readonly<Record<string, string>> = {
  source_changed: "来源已变化，需要重新选择版本",
  source_unavailable: "当前无法读取来源",
  source_version_unavailable: "选定的历史版本不可用",
  source_not_text: "这是附件，不直接放入文字上下文",
  budget_exceeded: "本次读取预算不足",
};

export function TaskInputs({ task }: { readonly task: ProjectTask }) {
  const bindings = task.context_bindings ?? [];
  const read = useQuery({
    queryKey: [...queryKeys.work.task(task.id), "inputs", task.revision],
    queryFn: ({ signal }) => workApi.inputs(task.id, signal), enabled: bindings.length > 0,
    retry: false,
  });
  return <section className="oc-object__section oc-work-section" aria-labelledby="task-inputs-title">
    <h2 id="task-inputs-title">本次依据 <small>按需读取，不复制整个项目背景</small></h2>
    {!bindings.length ? <p className="oc-resource-muted">还没有额外选择资料或方法。可用功能区「选择依据」补充；任务约定与直接上游交接仍然有效。</p>
      : <ul className="oc-object-list">{bindings.map((binding) => <li key={binding.ref} className="oc-object-row">
        <span><strong>{sourceName(binding.ref)}</strong><small>{binding.usage || binding.ref}</small></span>
        <span className="oc-object-row__end">{binding.required ? "必需" : "补充"} · 固定版本</span>
      </li>)}</ul>}
    {read.isFetching ? <p>正在核对选定版本…</p> : null}
    {read.isError ? <p role="alert">没能核对选定的依据，可以稍后重新打开这件事再看。<small>（{message(read.error)}）</small></p> : null}
    {read.data?.omissions.map((row) => <p role={row.required ? "alert" : "status"} key={row.ref}>
      {sourceName(row.ref)}：{REASONS[row.reason] ?? `暂时读不到（${row.reason}）`}{row.required ? "；先解决这项，再交给 Agent 开工。" : ""}
    </p>)}
    {read.data && read.data.complete ? <small className="oc-resource-muted">选定的必需来源可读；这不表示内容已被验证正确。</small> : null}
  </section>;
}

export function TaskInputForm({ task, onDone }: {
  readonly task: ProjectTask; readonly onDone: (text?: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [bindings, setBindings] = useState<readonly TaskInputBinding[]>(task.context_bindings ?? []);
  const [extra, setExtra] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const candidates = useQuery({
    queryKey: [...queryKeys.work.task(task.id), "input-candidates", query],
    queryFn: ({ signal }) => workApi.inputCandidates(task.id, query, signal), retry: false,
  });
  const toggle = (ref: string, label: string) => {
    setBindings((current) => current.some((row) => row.ref === ref)
      ? current.filter((row) => row.ref !== ref) : [...current, { ref, required: true, usage: label }]);
  };
  const rebase = (binding: TaskInputBinding) => {
    let ref = binding.ref;
    if (ref.startsWith("ctxg:v1:")) {
      const node = binding.version?.graph_version?.node_id;
      const current = typeof node === "string"
        ? candidates.data?.methods.candidates.find((row) => row.node_id === node) : undefined;
      if (!current) {
        setError("请先查找这项方法的当前版本，再选择它；不能用旧引用冒充新版本。");
        return;
      }
      ref = current.ref;
    }
    if (ref !== binding.ref && bindings.some((row) => row.ref === ref)) {
      setError("当前版本已在选择中，请移除旧引用，不要重复添加。");
      return;
    }
    setBindings((current) => current.map((row) => row.ref === binding.ref ? { ...row, ref, version: null } : row));
  };
  return <form className="oc-work-form" onSubmit={(event) => {
    event.preventDefault(); setBusy(true); setError("");
    void workApi.setInputs(task, bindings).then(async (receipt) => {
      reconcileWorkTaskReceipt(receipt);
      await invalidateAfterReceipt([queryKeys.work.all, queryKeys.space.all]);
      onDone("已保存本次依据及其读取版本。");
    }, (reason: unknown) => { setError(message(reason)); setBusy(false); });
  }}>
    <p>只选这次真正用到的资料与做法，最多 32 项。保存会固定可读取的版本；正在执行时先交还任务。</p>
    <label>查找资料与方法<input type="search" maxLength={200} value={query} onChange={(event) => setQuery(event.target.value)} /></label>
    {candidates.isPending ? <p>正在查找…</p> : candidates.isError ? <p role="alert">{message(candidates.error)}</p>
      : ([
        ["项目资料", candidates.data.documents],
        ["团队方法", candidates.data.methods],
      ] as const).map(([label, group]) => <fieldset key={label}><legend>{label}</legend>
        {!group.candidates.length ? <p>没有匹配项。</p> : group.candidates.map((candidate) =>
          <label key={candidate.ref} className="oc-work-form__check">
            <input type="checkbox" checked={bindings.some((row) => row.ref === candidate.ref)}
              disabled={!bindings.some((row) => row.ref === candidate.ref) && bindings.length >= 32}
              onChange={() => toggle(candidate.ref, candidate.description || candidate.name)} />
            <span>{candidate.name}<small>{candidate.description}</small></span>
          </label>)}
        {group.truncated ? <p>只显示部分候选，可缩小查找范围；未显示不代表不存在。</p> : null}
      </fieldset>)}
    {bindings.length ? <fieldset><legend>已选择 {bindings.length} 项</legend>
      {bindings.map((row) => <div key={row.ref}>
        <span>{row.usage || sourceName(row.ref)}</span>
        <label><input type="checkbox" checked={row.required}
          onChange={(event) => setBindings((current) => current.map((item) => item.ref === row.ref ? { ...item, required: event.target.checked } : item))} />必需</label>
        {row.version ? <button type="button" onClick={() => rebase(row)}>改用当前版本</button> : <small>保存时核对当前版本</small>}
        <button type="button" onClick={() => toggle(row.ref, row.usage)}>移除</button>
      </div>)}
    </fieldset> : null}
    <details><summary>引用其他有权访问的资料</summary>
      <label>稳定引用<input value={extra} onChange={(event) => setExtra(event.target.value)} placeholder="project://… 或 work://task/…/context/…" /></label>
      <button type="button" disabled={!extra.trim() || bindings.length >= 32} onClick={() => {
        const ref = extra.trim();
        if (!bindings.some((row) => row.ref === ref)) setBindings((current) => [...current, { ref, required: true, usage: "" }]);
        setExtra("");
      }}>加入选择</button>
    </details>
    {error ? <p role="alert">{error}</p> : null}
    <div className="oc-resource-dialog__actions"><button type="submit" disabled={busy}>{busy ? "正在保存…" : "保存依据"}</button>
      <button type="button" onClick={() => onDone()}>取消</button></div>
  </form>;
}

export function PrepareTaskForm({ task, onDone }: {
  readonly task: ProjectTask; readonly onDone: (text?: string) => void;
}) {
  const [acceptance, setAcceptance] = useState("");
  const [brief, setBrief] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const criteria = acceptance.split("\n").map((row) => row.trim()).filter(Boolean);
  return <form className="oc-work-form" onSubmit={(event) => {
    event.preventDefault(); setBusy(true); setError("");
    void workApi.prepare(task, criteria, brief).then(async (receipt) => {
      reconcileWorkTaskReceipt(receipt);
      await invalidateAfterReceipt([queryKeys.work.all, queryKeys.space.all]);
      onDone("执行约定已保存，可以让 Agent 领取。");
    }, (reason: unknown) => { setError(message(reason)); setBusy(false); });
  }}>
    <p>明确怎样才算完成。只改执行约定，不新建或替换这件工作。</p>
    <label>完成标准（每行一条）<textarea required value={acceptance} onChange={(event) => setAcceptance(event.target.value)} rows={5} /></label>
    <label>执行约定与注意事项<textarea value={brief} onChange={(event) => setBrief(event.target.value)} rows={5} /></label>
    {error ? <p role="alert">{error}</p> : null}
    <div className="oc-resource-dialog__actions"><button type="submit" disabled={busy || !criteria.length}>{busy ? "正在保存…" : "保存执行约定"}</button>
      <button type="button" onClick={() => onDone()}>取消</button></div>
  </form>;
}
