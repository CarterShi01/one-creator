import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import { F2ObjectWorkspace } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { agentApi, agentQueries, invalidateAfterReceipt, queryKeys, spaceApi, spaceQueries } from "@/query";
import { ProjectFilter, WorkTabs, workHref } from "./work-page";

/** One Project's `resources/automation.md` plus its dispatch state; only offered under a Project filter. */
export function WorkAutomation({ route, projects, onNavigate }: { readonly route: RouteSnapshot; readonly projects: readonly ProjectCard[]; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const slug = route.params.project ?? "";
  const title = projects.find((item) => item.slug === slug)?.title ?? slug;
  const dispatch = useQuery(agentQueries.projectDispatch(slug));
  const definitionRef = `project://${slug}/context/resources/automation.md`;
  const definition = useQuery(spaceQueries.resourceBody(slug, definitionRef));
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  useEffect(() => setDraft(definition.data?.content ?? `# ${title} 自动化\n\n## 触发条件\n\n## 执行动作\n\n## 验收与人工介入\n`), [definition.data?.content, title]);
  const saveDefinition = useMutation({
    mutationFn: () => spaceApi.writeResource(slug, definitionRef, draft, definition.data?.etag),
    onSuccess: async () => { setEditing(false); await client.invalidateQueries({ queryKey: queryKeys.space.resourceBody(slug, definitionRef) }); },
  });
  const row = dispatch.data?.projects.find((item) => item.project === slug);
  const held = dispatch.data?.held.filter((lease) => lease.project === slug) ?? [];
  const pause = useMutation({
    mutationFn: (paused: boolean) => agentApi.pause({ paused, project: slug }),
    onSuccess: async () => invalidateAfterReceipt([queryKeys.agent.all]),
  });
  return <F2ObjectWorkspace label="工作 · 自动化" state={(dispatch.isError && dispatch.data === undefined) ? "partial" : "normal"} route={{ canonicalHref: workHref({ view: "automation", project: slug }), restorationKey: "project-automation-title" }} onNavigate={onNavigate}
    identity={<IdentityBand eyebrow="工作" title="项目自动化" meta={<span>{title}</span>} actions={<ProjectFilter route={route} view="automation" projects={projects} onNavigate={onNavigate} />} />}
    tertiaryNavigation={<WorkTabs route={route} current="automation" onNavigate={onNavigate} />}
    primary={<section className="oc-project-automation" id="project-automation-title" tabIndex={-1}>
      <header><h2>{title} 如何持续运行</h2><p>定义留在项目资料中。就绪的自动 Task 由服务这个项目的 Agent 自己领取；OC 只记录，不调度也不启动 Agent。</p></header>
      <article className="oc-project-automation__definition"><header><div><span>项目内定义</span><strong>resources/automation.md</strong></div>{!editing ? <button type="button" onClick={() => setEditing(true)}>{definition.data ? "编辑说明" : "创建说明"}</button> : null}</header>
        {editing ? <><textarea aria-label="自动化说明" rows={16} value={draft} onChange={(event) => setDraft(event.target.value)} /><div><button type="button" disabled={saveDefinition.isPending || !draft.trim()} onClick={() => saveDefinition.mutate()}>保存项目定义</button><button type="button" onClick={() => { setEditing(false); setDraft(definition.data?.content ?? draft); }}>取消</button></div></> : definition.isPending ? <p>正在读取项目定义…</p> : definition.data ? <pre>{definition.data.content}</pre> : <p>尚未定义。这里先用普通项目文本描述触发条件、动作、验收与人工介入，不引入新的自动化模型。</p>}
        {saveDefinition.isError ? <p role="alert">{saveDefinition.error instanceof Error ? saveDefinition.error.message : "自动化说明保存失败"}</p> : null}
      </article>
    </section>}
    detail={<aside className="oc-project-automation__policy"><span>任务派发</span>{dispatch.isPending ? <p>正在读取派发状态…</p> : (dispatch.isError && dispatch.data === undefined) || !row ? <p role="alert">{dispatch.error instanceof Error ? dispatch.error.message : "派发状态暂不可达。"}</p> : <><strong>{row.paused ? "本项目已暂停派发" : row.accepting ? "正在接受领取" : "全局派发已暂停"}</strong><dl><div><dt>等待领取</dt><dd>{row.waiting} 个 Task</dd></div><div><dt>正在进行</dt><dd>{held.length} 个 Task</dd></div></dl><button type="button" disabled={pause.isPending} onClick={() => pause.mutate(!row.paused)}>{row.paused ? "恢复本项目派发" : "暂停本项目派发"}</button><p>暂停只影响新的领取；已经被领取的 Task 继续进行。</p></>}{pause.isError ? <p role="alert">{pause.error instanceof Error ? pause.error.message : "派发状态未能更新"}</p> : null}<button type="button" onClick={() => onNavigate(`/cockpit?v=automation&automation_view=running&project=${encodeURIComponent(slug)}`)}>查看本项目的执行情况</button></aside>}
    evidence={<EvidenceFooter {...(dispatch.data ? { observedAt: dispatch.data.observed_at } : {})} items={[{ label: "Definition", value: definitionRef }, { label: "Dispatch", value: row ? (row.paused ? "paused" : "accepting") : "unknown" }]} />} />;
}
