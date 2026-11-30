import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { ProjectTypeEntry, TypedProject } from "@oc/contract/project-types";
import { operationsApi } from "@/query/operations.api";
import { queryKeys } from "@/query/keys";
import { projectTypeChange, projectTypeKeys, projectTypeQueries, projectTypesApi } from "@/query/project-types.api";
import { useOperationMutation } from "@/query/operation-mutation";
import { sharingFailure } from "@/query/sharing-model";
import { Dialog } from "@/ui/primitives";
import { ResourcePage } from "../resource";
import "../user-center/user-center.css";

function typeHref(key = "", query = ""): string {
  return `/cockpit?${new URLSearchParams({ v: "projects", project_view: "types", ...(key ? { type_key: key } : {}), ...(query ? { q: query } : {}) })}`;
}
const ORIGIN = { builtin: "内置成员", captured: "你添加的团队成员", missing: "找不到对应成员" } as const;
const USAGE = { "builtin-type": "内置项目类型", "in-use": "有项目在用", "role-candidate": "团队成员，还没有项目用作类型" } as const;

function NewTypeForm({ onDone }: { readonly onDone: (created: boolean) => void }) {
  const client = useQueryClient();
  const roster = useQuery({ queryKey: queryKeys.operations.roster(), queryFn: ({ signal }) => operationsApi.roster(signal), retry: false });
  const hands = [...new Set((roster.data?.roles ?? []).flatMap((role) => typeof role.hand === "string" && role.hand ? [role.hand] : []))].sort();
  const [key, setKey] = useState("");
  const [description, setDescription] = useState("");
  const [instructions, setInstructions] = useState("");
  const [hand, setHand] = useState("");
  const create = useOperationMutation({
    mutationFn: () => {
      if (!/^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$/.test(key)) throw new Error("标识应为 1–32 位小写字母、数字和中划线，不能以中划线开头或结尾。");
      if (!hands.includes(hand) || !description.trim() || !instructions.trim()) throw new Error("请填写职责和做法，并选择由哪种 Agent 执行。");
      const block = instructions.replace(/\r\n/g, "\n").split("\n").map((line) => `  ${line}`).join("\n");
      return operationsApi.createDraft({
        kind: "role", target_scope: "role", name: key, title: `新增项目类型成员「${key}」`,
        reason: "在项目类型管理页创建",
        body: `schema: oc.team-graph-draft/1\nop: add_profile\nprofile: ${key}\nhand: ${hand}\ndescription: ${JSON.stringify(description.trim())}\ninstructions: |\n${block}\n`,
      });
    },
    retry: false,
    onSuccess: async () => {
      await Promise.all([queryKeys.operations.all, projectTypeKeys.all].map((queryKey) => client.invalidateQueries({ queryKey })));
      onDone(true);
    },
  });
  return <form className="oc-sharing-form" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
    <p>项目类型由一位团队成员来定义：它说明这类项目该怎么管。提交后先成为团队草案，你接纳之后才能给项目选用；不会因此启动任何 Agent。</p>
    <label>标识<small>定下后不能改，小写字母、数字和中划线。</small><input required value={key} maxLength={32} onChange={(event) => setKey(event.target.value)} placeholder="research-program" /></label>
    <label>职责与说明<input required value={description} onChange={(event) => setDescription(event.target.value)} /></label>
    <label>做法<textarea required rows={8} value={instructions} onChange={(event) => setInstructions(event.target.value)} placeholder="什么时候用、要先读哪些资料、必须遵守什么、怎样算完成" /></label>
    <label>由哪种 Agent 执行<select required value={hand} onChange={(event) => setHand(event.target.value)}><option value="">请选择</option>
      {hands.map((name) => <option key={name}>{name}</option>)}</select></label>
    {roster.isError ? <p role="alert">{sharingFailure(roster.error)} <button type="button" onClick={() => void roster.refetch()}>重新读取</button></p> : null}
    {!roster.isPending && !roster.isError && !hands.length ? <p role="status">团队里还没有可以执行的成员。请先到「我的团队」添加或恢复成员，再回来新建类型。</p> : null}
    {create.isError ? <p role="alert">{sharingFailure(create.error)}</p> : null}
    <div className="oc-sharing-actions"><button type="submit" className="primary" disabled={create.isPending || !hand || roster.isPending}>提交为团队草案</button>
      <button type="button" disabled={create.isPending} onClick={() => onDone(false)}>取消</button></div>
  </form>;
}

export function ProjectTypesPage({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const catalog = useQuery(projectTypeQueries.catalog());
  const [search, setSearch] = useState(route.params.q || "");
  const [creating, setCreating] = useState(false);
  const [notice, setNotice] = useState("");
  const [plan, setPlan] = useState<{ readonly project: TypedProject; readonly types: readonly string[]; readonly entry: ProjectTypeEntry } | null>(null);
  const key = route.params.type_key || "";
  const selected = catalog.data?.entries.find((entry) => entry.key === key);
  const needle = (route.params.q || "").trim().toLocaleLowerCase();
  const entries = catalog.data?.entries.filter((entry) => !needle || `${entry.key} ${entry.title} ${entry.description}`.toLocaleLowerCase().includes(needle)) ?? [];
  const apply = useOperationMutation({
    mutationFn: (current: NonNullable<typeof plan>) => projectTypesApi.update(current.project, current.types),
    retry: false,
    onSuccess: async () => {
      setPlan(null); setNotice("项目的类型已更新。不会因此自动运行任何 Agent。");
      await Promise.all([projectTypeKeys.all, queryKeys.space.all].map((queryKey) => client.invalidateQueries({ queryKey })));
    },
  });
  const propose = (project: TypedProject, entry: ProjectTypeEntry) => {
    setNotice("");
    try { setPlan({ project, entry, types: projectTypeChange(project, entry.key, !project.types.includes(entry.key), catalog.data!) }); }
    catch (error) { setNotice(sharingFailure(error)); }
  };
  return <ResourcePage module="team" label="项目类型管理" onNavigate={onNavigate} primaryPending={catalog.isPending}
    target={selected ? { kind: "member", id: selected.key, title: selected.title } : undefined}
    facts={selected ? new Set(selected.status === "resolved" ? ["member.accepted"] : []) : undefined}
    bar={<strong>类型管理{selected ? ` / ${selected.title}` : ""}</strong>}
    collection={<div className="oc-catalog-page" aria-label="项目类型管理">
    <header><h1 tabIndex={-1} data-restoration-key="surface-title">类型管理</h1>
      <p>类型决定一个项目必须按谁的做法来管：每种类型对应一位同名的团队成员。它不是标签，也不会在后台常驻运行。
        这里列出你能看到的项目正在用的类型，以及还可以拿来当类型的团队成员。</p></header>
    <div className="oc-region-bar"><button type="button" onClick={() => setCreating(true)}>新建类型</button>
      <button type="button" onClick={() => onNavigate("/cockpit?v=team")}>到我的团队改做法</button>
      <button type="button" disabled={catalog.isFetching} onClick={() => { setPlan(null); void catalog.refetch(); }}>重新读取</button>
      <form className="oc-catalog-page__filters" onSubmit={(event) => { event.preventDefault(); onNavigate(typeHref(key, search)); }}>
        <input aria-label="查找项目类型" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="类型、做法、成员…" /><button type="submit">查找</button></form></div>
    {catalog.isPending ? <p role="status" className="oc-catalog-page__content">正在读取类型…</p> : null}
    {catalog.isError ? <p role="alert" className="oc-catalog-page__content">{sharingFailure(catalog.error)} 团队没读出来，不代表类型不存在。</p> : null}
    {notice ? <p role="status" className="oc-catalog-page__content">{notice}</p> : null}
    <div className="oc-catalog-page__layout">
      <nav className="oc-catalog-page__list" aria-label="项目类型目录">
        {!catalog.isPending && !catalog.isError && !entries.length ? <p>没有找到匹配的类型；可以新建一个。</p> : null}
        {entries.map((entry) => <button type="button" key={entry.key} aria-current={entry.key === key} onClick={() => onNavigate(typeHref(entry.key, route.params.q))}>
          <strong>{entry.title} · {entry.key}</strong><small>{USAGE[entry.usage]}</small><span>{entry.status === "missing" ? "成员缺失，用它的项目暂时不能修改" : ORIGIN[entry.origin]} · {entry.projects.length} 个可见项目引用</span>
        </button>)}</nav>
      <article className="oc-catalog-page__detail">
        {!key ? <><h2>选一个类型，看它的成员和影响</h2><p>goal 和 area 是内置的两种类型。给项目添加或移除类型时，新旧类型对应的成员都必须在团队里。</p></>
          : !selected && !catalog.isPending && !catalog.isError ? <p role="alert">找不到这个类型；请重新读取。</p>
          : selected ? <>
            <h2>{selected.title}</h2><p>{selected.description || "这位成员还没有写说明。"}</p>
            <dl><div><dt>标识</dt><dd><code>{selected.key}</code></dd></div>
              <div><dt>来源</dt><dd>{ORIGIN[selected.origin]} · {USAGE[selected.usage]}</dd></div>
              <div><dt>状态</dt><dd>{selected.status === "resolved" ? "成员在团队里，可以使用" : "成员缺失，用它的项目暂时不能修改"}</dd></div>
              <div><dt>做法</dt><dd>{selected.skills.join("、") || "写在成员自己的说明里"}</dd></div>
              <div><dt>适用的 Agent</dt><dd>{selected.compatible_harnesses.join("、") || "没有注明"}</dd></div></dl>
            <details><summary>版本信息</summary><p>成员 <code>{selected.role_ref}</code> · 版本 <code>{selected.graph_version?.revision || "未记录"}</code>
              {selected.graph_version?.reference ? <> · <code>{selected.graph_version.reference}</code></> : null}</p></details>
            {selected.status === "resolved" ? <button type="button" onClick={() => onNavigate(`/cockpit?${new URLSearchParams({ v: "team", obj: `role:${selected.key}` })}`)}>打开这位成员，改它的做法</button>
              : <p role="alert">请先到「我的团队」把这位同名成员恢复、重新导入或重新接纳。成员回来之前，用这个类型的项目不能修改类型。</p>}
            <h3>哪些项目在用</h3>
            <p>只列出你能看到的项目。改成员的做法、停用或改名之前，先看看会影响哪些项目；这里不会替你批量修改项目。</p>
            <ul className="oc-catalog-page__projects">{catalog.data?.projects.map((project) => <li key={project.slug}>
              <a href={`/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project.slug}` })}`} onClick={(event) => {
                if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                event.preventDefault(); onNavigate(`/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project.slug}` })}`);
              }}>{project.title}</a>
              <span>{project.types.join("、") || "无类型"} · {project.status}</span>
              <button type="button" disabled={apply.isPending || project.status === "archived"} onClick={() => propose(project, selected)}>
                {project.types.includes(selected.key) ? "从这个项目移除" : "用到这个项目"}</button>
            </li>)}</ul>
          </> : null}
      </article>
    </div>
    <Dialog open={creating} title="新建项目类型" onOpenChange={setCreating}>
      <h2>新建项目类型</h2>{creating ? <NewTypeForm onDone={(created) => {
        setCreating(false); if (created) setNotice("已提交为团队草案。请到「我的团队」的「等你决定」里接纳，接纳后才能给项目选用。");
      }} /> : null}
    </Dialog>
    <Dialog open={plan !== null} title="确认项目类型变更" onOpenChange={(open) => { if (!open && !apply.isPending) setPlan(null); }}>
      <h2>修改「{plan?.project.title}」的类型？</h2><p>如果这个项目在你确认之前被别处改过，这次修改会被拒绝，不会覆盖别人的改动。</p>
      <p>原类型：{plan?.project.types.join("、") || "无"} → 新类型：{plan?.types.join("、") || "无"}</p>
      <p>新旧类型对应的成员都必须在团队里。这只改变项目按谁的做法来管，不会改写项目内容、启动 Agent 或新建工作。</p>
      <button type="button" disabled={apply.isPending} onClick={() => setPlan(null)}>取消</button>
      <button type="button" className="primary" disabled={apply.isPending || !plan} onClick={() => { if (plan) apply.mutate(plan); }}>确认修改</button>
      {apply.isError ? <p role="alert">{sharingFailure(apply.error)} 请关闭后重新读取，再试一次。</p> : null}
    </Dialog>
  </div>} />;
}
