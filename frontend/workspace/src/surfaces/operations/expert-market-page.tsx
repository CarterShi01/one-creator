import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { ImportPreview } from "@oc/contract/sharing";
import { useOperationMutation } from "@/query/operation-mutation";
import { sharingApi } from "@/query/sharing.api";
import { sharingQueries } from "@/query/sharing.queries";
import { sharingFailure } from "@/query/sharing-model";
import { ImportReview } from "../user-center/sharing-components";
import { ResourcePage } from "../resource";
import "../user-center/user-center.css";

function marketHref(query: string, harness: string, entry = ""): string {
  return `/cockpit?${new URLSearchParams({ v: "team", team_view: "market", ...(entry ? { entry_id: entry } : {}), ...(harness ? { harness } : {}), ...(query ? { q: query } : {}) })}`;
}

export function ExpertMarketPage({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const query = route.params.q || "";
  const harness = route.params.harness || "";
  const [search, setSearch] = useState(query);
  const [filter, setFilter] = useState(harness);
  const [preview, setPreview] = useState<{ readonly entry: string; readonly value: ImportPreview } | null>(null);
  const catalog = useQuery(sharingQueries.catalog(query, harness));
  const selected = catalog.data?.entries.find((entry) => entry.id === route.params.entry_id);
  const prepare = useOperationMutation({
    mutationFn: (id: string) => sharingApi.previewCatalog(id),
    retry: false,
    onSuccess: (value, entry) => setPreview({ entry, value: value.preview }),
  });
  const harnesses = [...new Set(catalog.data?.entries.flatMap((entry) => entry.harnesses) ?? [])].sort();
  return <ResourcePage module="team" label="专家市场" onNavigate={onNavigate} primaryPending={catalog.isPending}
    target={selected ? { kind: "member", id: selected.id, title: selected.name } : undefined}
    facts={new Set()} bar={<strong>专家市场{selected ? ` / ${selected.name}` : ""}</strong>}
    collection={<div className="oc-catalog-page" aria-label="专家市场">
    <header><h1 tabIndex={-1} data-restoration-key="surface-title">专家市场</h1>
      <p>精选可采用的真实 Team 资源包，不是当前团队能力的镜像。搜索、预览并明确加入后才改变本实例；不会自动执行技能、安装插件或授予外部工具权限。</p>
      <p>兼容性来自包的声明，不代表已逐一实测各模型 / Agent；最终依赖与冲突以当前实例的预览为准。</p>
      <p>通用包只增加职责与方法，不绑定执行 Agent，也不能作为工作分配的 Profile。执行专用包仍保留自己的 Hand 声明；采纳不会自动执行。</p>
      <p>目录来源：{catalog.data?.source || "等待服务端提供"}。未配置官方分享仍可读取实例内精选目录；离线缓存不是最新安装状态的证明。</p></header>
    <div className="oc-region-bar"><form className="oc-catalog-page__filters" onSubmit={(event) => {
      event.preventDefault(); setPreview(null); onNavigate(marketHref(search.trim(), filter.trim()));
    }}><label>场景与方法<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <label>兼容 harness（声明）<input list="expert-harnesses" value={filter} onChange={(event) => setFilter(event.target.value)} placeholder="全部" />
        <datalist id="expert-harnesses">{harnesses.map((name) => <option key={name} value={name} />)}</datalist></label><button type="submit">查询目录</button></form>
      <button type="button" disabled={catalog.isFetching} onClick={() => void catalog.refetch()}>重新读取</button>
      <button type="button" onClick={() => onNavigate("/cockpit?v=team")}>我的团队</button></div>
    {catalog.isPending ? <p role="status" className="oc-catalog-page__content">正在读取专家目录…</p> : null}
    {catalog.isError ? <p role="alert" className="oc-catalog-page__content">{sharingFailure(catalog.error)} 不会将目录读取失败显示为空市场；缓存条目可能过时。</p> : null}
    {!catalog.isPending && !catalog.isError && !catalog.data?.entries.length ? <p className="oc-catalog-page__content">当前条件没有条目。清除筛选后重试；这不代表市场功能已经安装任何成员。</p> : null}
    <div className="oc-catalog-page__layout">
      <nav className="oc-catalog-page__list" aria-label="精选专家">{catalog.data?.entries.map((entry) =>
        <button type="button" key={entry.id} aria-current={entry.id === selected?.id} onClick={() => { setPreview(null); onNavigate(marketHref(query, harness, entry.id)); }}>
          <strong>{entry.name}</strong><span>{entry.scenario}</span><small>{entry.version} · {entry.installed ? "服务器报告已安装" : "尚未加入"} · {entry.harnesses.join(" / ") || "未声明兼容性"}</small>
        </button>)}</nav>
      <article className="oc-catalog-page__detail">
        {!route.params.entry_id ? <><h2>选择专家，核对来源与兼容</h2><p>真正的依赖与冲突以包级预览为准。展示兼容 harness 不表示所需工具、账号或凭据已经被授权。</p></>
          : !selected && !catalog.isPending && !catalog.isError ? <p role="alert">当前查询中没有这个条目；可能被筛选或目录已更新，请重新查询。</p>
          : selected ? <><h2>{selected.name}</h2><p>{selected.description}</p>
            <dl><div><dt>适用场景</dt><dd>{selected.scenario}</dd></div><div><dt>兼容 harness（声明）</dt><dd>{selected.harnesses.join("、") || "未声明，不推断通用兼容"}</dd></div>
              <div><dt>来源 / 发布版本</dt><dd>{selected.source} / {selected.version}</dd></div><div><dt>许可</dt><dd>{selected.license || "未声明，采用前请核对"}</dd></div>
              <div><dt>资源包摘要</dt><dd><code>{selected.package_digest}</code></dd></div><div><dt>本实例状态</dt><dd>{selected.installed ? "目录报告已安装（更新仍需预览，不能静默覆盖）" : "尚未加入"}</dd></div></dl>
            <button type="button" className="primary" disabled={prepare.isPending || preview?.entry === selected.id} onClick={() => prepare.mutate(selected.id)}>
              {prepare.isPending ? "正在读取真实资源包…" : "预览兼容、文件与加入路径"}</button>
            {prepare.isError && prepare.variables === selected.id ? <p role="alert">{sharingFailure(prepare.error)}</p> : null}
            {preview?.entry === selected.id ? <ImportReview key={preview.value.id} preview={preview.value} onClose={() => setPreview(null)} onNavigate={onNavigate}
              onCommitted={() => { void catalog.refetch(); }} /> : null}
          </> : null}
      </article>
    </div>
  </div>} />;
}
