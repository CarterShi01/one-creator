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
const ORIGIN = { builtin: "内置 Team", captured: "本实例添加的 Team 成员 / 内容", missing: "未解析到成员" } as const;
const USAGE = { "builtin-type": "内置项目类型", "in-use": "项目正在引用", "role-candidate": "可选 Team Role，尚未作为项目类型引用" } as const;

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
      if (!/^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$/.test(key)) throw new Error("稳定 key 应为 1–32 位小写字母、数字和中划线，不能以中划线结尾。");
      if (!hands.includes(hand) || !description.trim() || !instructions.trim()) throw new Error("请填写职责、管理方法并选择现有运行适配。");
      const block = instructions.replace(/\r\n/g, "\n").split("\n").map((line) => `  ${line}`).join("\n");
      return operationsApi.createDraft({
        kind: "role", target_scope: "role", name: key, title: `新增项目类型成员「${key}」`,
        reason: "在项目类型管理页创建，通过既有 Team 草案治理",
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
    <p>复用 Team Role，不新建 Goal 或另一张类型权威表。提交后成为团队草案，接纳后才出现在可选类型中；不会启动常驻 Agent。</p>
    <label>稳定 key<input required value={key} maxLength={32} onChange={(event) => setKey(event.target.value)} placeholder="research-program" /></label>
    <label>职责与说明<input required value={description} onChange={(event) => setDescription(event.target.value)} /></label>
    <label>管理方法<textarea required rows={8} value={instructions} onChange={(event) => setInstructions(event.target.value)} placeholder="何时使用、要读的资源、必须遵守的方法与完成条件" /></label>
    <label>运行适配<select required value={hand} onChange={(event) => setHand(event.target.value)}><option value="">选择当前 Team 使用的适配</option>
      {hands.map((name) => <option key={name}>{name}</option>)}</select></label>
    {roster.isError ? <p role="alert">{sharingFailure(roster.error)} <button type="button" onClick={() => void roster.refetch()}>重新读取</button></p> : null}
    {!roster.isPending && !roster.isError && !hands.length ? <p role="status">当前 Team 没有提供可复用的运行适配。请先在我的团队恢复或初始化成员，不会猜测一个可运行的 hand。</p> : null}
    {create.isError ? <p role="alert">{sharingFailure(create.error)}</p> : null}
    <div className="oc-sharing-actions"><button type="submit" className="primary" disabled={create.isPending || !hand || roster.isPending}>提交 Team 类型成员草案</button>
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
      setPlan(null); setNotice("Project owner 已按所读 revision 应用类型列表；类型成员不会因此自动运行。");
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
      <p>类型是现有 Project.types 对同名 Team Role 的必需约束，不是标签、独立 Goal 模型或后台常驻 Agent。
        目录只投影当前可见项目与已接纳成员，未被引用的普通 Role 明确标为候选。</p></header>
    <div className="oc-region-bar"><button type="button" onClick={() => setCreating(true)}>新建类型成员草案</button>
      <button type="button" onClick={() => onNavigate("/cockpit?v=team")}>在我的团队管理方法</button>
      <button type="button" disabled={catalog.isFetching} onClick={() => { setPlan(null); void catalog.refetch(); }}>读取最新目录</button>
      <form className="oc-catalog-page__filters" onSubmit={(event) => { event.preventDefault(); onNavigate(typeHref(key, search)); }}>
        <input aria-label="查找项目类型" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="类型、方法、成员…" /><button type="submit">查找</button></form></div>
    {catalog.isPending ? <p role="status" className="oc-catalog-page__content">正在读取 Project / Team 类型目录…</p> : null}
    {catalog.isError ? <p role="alert" className="oc-catalog-page__content">{sharingFailure(catalog.error)} 不能把 Team 读取失败当作类型缺失。</p> : null}
    {notice ? <p role="status" className="oc-catalog-page__content">{notice}</p> : null}
    <div className="oc-catalog-page__layout">
      <nav className="oc-catalog-page__list" aria-label="项目类型目录">
        {!catalog.isPending && !catalog.isError && !entries.length ? <p>没有匹配类型或可选成员；可先创建 Team 类型成员草案。</p> : null}
        {entries.map((entry) => <button type="button" key={entry.key} aria-current={entry.key === key} onClick={() => onNavigate(typeHref(entry.key, route.params.q))}>
          <strong>{entry.title} · {entry.key}</strong><small>{USAGE[entry.usage]}</small><span>{entry.status === "missing" ? "缺失，引用项目会被写门阻断" : ORIGIN[entry.origin]} · {entry.projects.length} 个可见项目引用</span>
        </button>)}</nav>
      <article className="oc-catalog-page__detail">
        {!key ? <><h2>选择类型，核对成员与影响</h2><p>已有 goal / area 仍是普通 Project 类型。为项目添加或移除类型会走 Project CAS 写入口，移除也必须解析新旧类型的并集。</p></>
          : !selected && !catalog.isPending && !catalog.isError ? <p role="alert">当前目录找不到这个类型；请读取最新目录，不会静默当成标签。</p>
          : selected ? <>
            <h2>{selected.title}</h2><p>{selected.description || "当前 Team 投影未提供说明。"}</p>
            <dl><div><dt>稳定 key / 成员</dt><dd><code>{selected.key} / {selected.role_ref}</code></dd></div>
              <div><dt>来源</dt><dd>{ORIGIN[selected.origin]} · {USAGE[selected.usage]}</dd></div>
              <div><dt>解析</dt><dd>{selected.status === "resolved" ? "已解析" : "缺失（fail-closed）"}</dd></div>
              <div><dt>精确版本</dt><dd><code>{selected.graph_version?.revision || "当前 Team 未提供版本坐标，不能声称已固定版本"}</code></dd></div>
              <div><dt>版本引用</dt><dd><code>{selected.graph_version?.reference || "未提供"}</code></dd></div>
              <div><dt>方法 Skill</dt><dd>{selected.skills.join("、") || "以成员正文方法为准"}</dd></div>
              <div><dt>兼容 harness</dt><dd>{selected.compatible_harnesses.join("、") || "未声明，不推断通用兼容"}</dd></div></dl>
            {selected.status === "resolved" ? <button type="button" onClick={() => onNavigate(`/cockpit?${new URLSearchParams({ v: "team", obj: `role:${selected.key}` })}`)}>打开类型成员 / 编辑方法草案</button>
              : <p role="alert">必须先恢复、重新导入或重新接纳此同名 Team Role。仅从项目中删除缺失 key 不能绕过现有约束。</p>}
            <h3>引用项目与应用 / 移除</h3>
            <p>只统计你可见的项目，不据此声称没有其他引用。修改成员方法或停用 / 改名之前，应检查这些影响；此页不自动批量改项目。</p>
            <ul className="oc-catalog-page__projects">{catalog.data?.projects.map((project) => <li key={project.slug}>
              <a href={`/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project.slug}` })}`} onClick={(event) => {
                if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                event.preventDefault(); onNavigate(`/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${project.slug}` })}`);
              }}>{project.title}</a>
              <span>revision {project.revision} · {project.types.join("、") || "无类型"} · {project.status}</span>
              <button type="button" disabled={apply.isPending || project.status === "archived"} onClick={() => propose(project, selected)}>
                {project.types.includes(selected.key) ? "从此项目移除类型" : "应用到此项目"}</button>
            </li>)}</ul>
          </> : null}
      </article>
    </div>
    <Dialog open={creating} title="新建项目类型成员" onOpenChange={setCreating}>
      <h2>新建项目类型成员</h2>{creating ? <NewTypeForm onDone={(created) => {
        setCreating(false); if (created) setNotice("已提交 Team 草案，请到我的团队的「等你决定」核对；未接纳前不会成为可用类型。");
      }} /> : null}
    </Dialog>
    <Dialog open={plan !== null} title="确认项目类型变更" onOpenChange={(open) => { if (!open && !apply.isPending) setPlan(null); }}>
      <h2>修改「{plan?.project.title}」的类型？</h2><p>所读 Project revision：{plan?.project.revision}；并发修改会被服务器拒绝，不会覆盖。</p>
      <p>原类型：{plan?.project.types.join("、") || "无"} → 新类型：{plan?.types.join("、") || "无"}</p>
      <p>服务器仍解析全部新旧 required roles。这只改变方法约束，不会自动重写项目内容、启动 Agent 或创建工作。</p>
      <button type="button" disabled={apply.isPending} onClick={() => setPlan(null)}>取消</button>
      <button type="button" className="primary" disabled={apply.isPending || !plan} onClick={() => { if (plan) apply.mutate(plan); }}>按此 revision 应用</button>
      {apply.isError ? <p role="alert">{sharingFailure(apply.error)} 请关闭确认并读取最新目录后重新核对。</p> : null}
    </Dialog>
  </div>} />;
}
