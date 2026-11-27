import { useQuery } from "@tanstack/react-query";
import { spaceQueries } from "@/query/space.queries";
import { sharingApi } from "@/query/sharing.api";
import { sharingFailure } from "@/query/sharing-model";
import { useOperationMutation } from "@/query/operation-mutation";
import { updateConnectionState } from "@/query/connection-state";
import { MobileProjectContext } from "./MobileProjectContext";
import { mobileUserHref, navigateMobileHref, useMobileLocation } from "./mobile-router";

export function MobileLibrarySurface() {
  const location = useMobileLocation();
  const params = new URL(location, window.location.origin).searchParams;
  const project = params.get("project") || "";
  const index = useQuery({ ...spaceQueries.index("", ""), enabled: !project });
  const create = useOperationMutation({
    mutationFn: () => sharingApi.createDraft({ source_ref: `project://${project}` }),
    retry: false,
    onSuccess: (value) => navigateMobileHref(mobileUserHref("sent", { draft: value.draft.id })),
    onError: (error) => updateConnectionState({ actionError: sharingFailure(error) }),
  });
  return <section className="oc-mobile-next__surface" aria-label="轻量项目资料">
    <header className="oc-mobile-next__heading"><h1>资料</h1><p>只读项目信息、笔记和资料。类型管理、Team 治理、重型编辑与依赖图请使用桌面客户端。</p></header>
    {project ? <><button type="button" onClick={() => navigateMobileHref("/m/library")}>← 全部项目</button>
      <MobileProjectContext key={project} project={project} initiallyOpen initialPath={params.get("path") || ""} initialRef={params.get("doc") || ""} />
      <section><h2>分享当前项目</h2><p>生成该项目允许导出范围的本地快照，不会上传官方。下一步核对完整文件清单、版本、收件人与隐私，再由你决定是否发送。</p>
        <button type="button" disabled={create.isPending} onClick={() => { create.mutate(); navigateMobileHref(mobileUserHref("sent")); }}>生成本实例分享草稿</button>
        {create.isError ? <p role="alert">{sharingFailure(create.error)}</p> : null}</section>
    </> : <>
      {index.isPending ? <p role="status">正在读取项目…</p> : null}
      {index.isError ? <p role="alert">{sharingFailure(index.error)} <button onClick={() => void index.refetch()}>重新读取</button></p> : null}
      {!index.isPending && !index.isError && !index.data?.projects.length ? <p>当前账号没有可见项目。</p> : null}
      <div className="oc-mobile-next__list">{index.data?.projects.map((item) => <article key={item.slug}><h2>{item.title}</h2><p>{item.description}</p>
        <button type="button" onClick={() => navigateMobileHref(`/m/library?${new URLSearchParams({ project: item.slug })}`)}>查看资料</button></article>)}</div>
    </>}
  </section>;
}
