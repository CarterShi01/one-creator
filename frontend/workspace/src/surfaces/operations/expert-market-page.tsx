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
  const [readyOnly, setReadyOnly] = useState(false);
  const [preview, setPreview] = useState<{ readonly entry: string; readonly value: ImportPreview } | null>(null);
  const catalog = useQuery(sharingQueries.catalog(query, harness));
  const selected = catalog.data?.entries.find((entry) => entry.id === route.params.entry_id);
  const shown = (catalog.data?.entries ?? []).filter((entry) => !readyOnly || entry.ready !== false);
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
      <p>一批精选的专家：每位都是一套写好的职责和做法，加入后成为你团队里的成员。这里列的是可以加入的，不是你已经有的。</p>
      <p>先预览、再确认，才会加入你的团队。加入不会运行任何东西，不会安装插件，也不会给任何工具授权。</p>
      <p>「适用的 Agent」是专家自己注明的，没有逐一实测；能不能加入、缺什么，以预览结果为准。</p></header>
    <div className="oc-region-bar"><form className="oc-catalog-page__filters" onSubmit={(event) => {
      event.preventDefault(); setPreview(null); onNavigate(marketHref(search.trim(), filter.trim()));
    }}><label>场景与方法<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <label>适用的 Agent<input list="expert-harnesses" value={filter} onChange={(event) => setFilter(event.target.value)} placeholder="全部" />
        <datalist id="expert-harnesses">{harnesses.map((name) => <option key={name} value={name} />)}</datalist></label><button type="submit">查找</button></form>
      <label><input type="checkbox" checked={readyOnly} onChange={(event) => setReadyOnly(event.target.checked)} /> 只看现在就能加入的</label>
      <button type="button" disabled={catalog.isFetching} onClick={() => void catalog.refetch()}>重新读取</button>
      <button type="button" onClick={() => onNavigate("/cockpit?v=team")}>我的团队</button></div>
    {catalog.isPending ? <p role="status" className="oc-catalog-page__content">正在读取专家目录…</p> : null}
    {catalog.isError ? <p role="alert" className="oc-catalog-page__content">{sharingFailure(catalog.error)} 市场没读出来，不代表里面没有专家。</p> : null}
    {!catalog.isPending && !catalog.isError && !catalog.data?.entries.length ? <p className="oc-catalog-page__content">没有找到符合条件的专家，换个条件再试。</p> : null}
    <div className="oc-catalog-page__layout">
      <nav className="oc-catalog-page__list" aria-label="精选专家">{shown.map((entry) =>
        <button type="button" key={entry.id} aria-current={entry.id === selected?.id} onClick={() => { setPreview(null); onNavigate(marketHref(query, harness, entry.id)); }}>
          <strong>{entry.name}</strong><span>{entry.scenario}</span><small>{entry.version} · {entry.installed ? "已加入" : entry.ready === false ? "还缺前置" : "尚未加入"} · {entry.harnesses.join(" / ") || "未注明适用的 Agent"}</small>
        </button>)}</nav>
      <article className="oc-catalog-page__detail">
        {!route.params.entry_id ? <><h2>选一位专家，看看它做什么</h2><p>它需要什么、和你现有的成员有没有冲突，点预览就能看到。专家注明适用某种 Agent，不代表它要用的工具或账号已经授权。</p></>
          : !selected && !catalog.isPending && !catalog.isError ? <p role="alert">找不到这位专家；可能被筛选条件排除了，请清除条件再找。</p>
          : selected ? <><h2>{selected.name}</h2><p>{selected.description}</p>
            <dl><div><dt>适用场景</dt><dd>{selected.scenario}</dd></div><div><dt>适用的 Agent</dt><dd>{selected.harnesses.join("、") || "没有注明"}</dd></div>
              <div><dt>来源 / 版本</dt><dd>{selected.source} / {selected.version}</dd></div><div><dt>许可</dt><dd>{selected.license || "没有注明，加入前请自行确认"}</dd></div>
              <div><dt>加入后</dt><dd>{selected.adds ? `新增一位成员「${selected.adds.member}」，${selected.adds.assignable ? "可以给它指派工作" : "只提供职责和做法，不直接执行工作"}` : "新增一位成员"}</dd></div>
              <div><dt>需要先具备</dt><dd>{selected.requires?.length ? selected.requires.map((row) =>
                `团队里有用 ${row.name} 执行的成员（${row.met === true ? "已具备" : row.met === false ? "还没有" : "没能确认"}）`).join("；") : "不需要别的前置"}</dd></div>
              <div><dt>在我的团队里</dt><dd>{selected.installed ? "已加入（有新版本时仍需预览后再更新）" : "尚未加入"}</dd></div></dl>
            <details><summary>校验信息</summary><p>校验码 <code>{selected.package_digest}</code></p></details>
            <button type="button" className="primary" disabled={prepare.isPending || preview?.entry === selected.id} onClick={() => prepare.mutate(selected.id)}>
              {prepare.isPending ? "正在准备预览…" : "预览并加入…"}</button>
            {prepare.isError && prepare.variables === selected.id ? <p role="alert">{sharingFailure(prepare.error)}</p> : null}
            {preview?.entry === selected.id ? <ImportReview key={preview.value.id} preview={preview.value} onClose={() => setPreview(null)} onNavigate={onNavigate}
              onCommitted={() => { void catalog.refetch(); }} /> : null}
          </> : null}
      </article>
    </div>
  </div>} />;
}
