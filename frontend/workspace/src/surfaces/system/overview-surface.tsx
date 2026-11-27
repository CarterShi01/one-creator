import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { InstanceAddress } from "@oc/contract/instance-address";
import type { InstanceUpdate, InstanceUpdatePhase } from "@oc/contract/instance-update";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { F10SettingsAdmission } from "@/floorplans";
import { IdentityBand } from "@/ui";
import { Dialog, SkeletonText } from "@/ui/primitives";
import { queryKeys, safeOrigin, serverInfoQueries, systemApi, systemQueries } from "@/query";
import { AddressEditor, CertificateLine, day } from "./instance-address";
import "./overview-surface.css";

const OVERVIEW_HREF = "/cockpit?v=system";
const APP_UPDATES_HREF = "/cockpit?v=settings&settings_view=updates";

const working = new Set<InstanceUpdatePhase>(["requested", "checking", "downloading", "preparing", "restarting", "rolling_back"]);

/** Where the host's own updater is, in one sentence. */
function phaseText(update: InstanceUpdate): string {
  switch (update.phase) {
    case "requested": return "已提交，马上开始检查。";
    case "checking": return "正在检查官网签名版本…";
    case "downloading": return `正在后台下载并校验…${update.percent == null ? "" : ` ${update.percent}%`}`;
    case "preparing": return "新版本已验证，正在后台准备切换。";
    case "restarting": return "正在切换版本，这台主机会短暂断开。";
    case "rolling_back": return "新版本没有通过健康检查，正在自动恢复。";
    case "rolled_back": return "新版本没有通过健康检查，已自动恢复到原版本。";
    case "failed": return update.error || "这次检查没有完成；当前版本没有被替换。";
    case "ready": return update.updated ? "已更新并通过健康检查。" : "已是最新";
    default: return "已是最新";
  }
}

/** The host is on this computer when it says so, or when it is not a server that updates itself. */
function hostIsLocal(address: InstanceAddress | undefined, update: InstanceUpdate | undefined): boolean {
  if (address?.placement) return address.placement !== "private-cloud";
  return update ? !update.managed : false;
}

/**
 * 主机 › 概览: where this host is, which OC it runs and whether that keeps
 * itself up to date. Three rows; files, members and running state each have
 * their own page.
 */
export function HostOverviewSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const address = useQuery(systemQueries.address());
  const update = useQuery(systemQueries.update());
  // The official site is whatever this OC was deployed with.
  const official = safeOrigin(useQuery(serverInfoQueries.get()).data?.official_origin);
  const [editing, setEditing] = useState(route.params.settings_view === "address");
  const [confirming, setConfirming] = useState(false);
  const request = useMutation({
    mutationFn: systemApi.requestUpdate,
    onSuccess: (value) => { setConfirming(false); client.setQueryData(queryKeys.system.update(), value); },
  });
  const local = hostIsLocal(address.data, update.data);
  const host = address.data?.public_host ?? address.data?.origin?.replace(/^https?:\/\//, "") ?? null;
  const place = local ? "这台电脑" : host ?? "你自己的服务器";
  const busy = update.data ? working.has(update.data.phase) : false;

  const location = address.isPending ? <dd><SkeletonText label="正在读取主机位置" width="14em" /></dd>
    : !address.data ? <dd>暂时读不到这台主机的位置。<button type="button" className="quiet" onClick={() => void address.refetch()}>重新读取</button></dd>
    : local ? <dd><strong>这台电脑</strong><small>只有这台电脑上的应用和 Agent 能访问，不对外开放任何端口。</small>
      {address.data.origin ? <small><code>{address.data.origin}</code></small> : null}
      <small>想用手机、其他电脑或云端的 Agent 访问，需要把 OC 装到你自己的服务器上；数据可以在「运行中心 › 文件」导出后在服务器上导入。
        {official ? <> <a href={`${official}/#linux-headless`} target="_blank" rel="noreferrer">查看服务器安装方法</a></> : null}</small></dd>
    : <dd><strong>你自己的服务器</strong>
      <small><code>{address.data.origin ?? host ?? "—"}</code>{address.data.address_kind ? `（${address.data.address_kind === "ip" ? "公网 IP" : "自己的域名"}）` : ""}</small>
      {address.data.certificate ? <small>HTTPS 证书<CertificateLine address={address.data} /></small> : null}
      {address.data.pending_host ? <small role="status">正在换到 <code>{address.data.pending_host}</code>。</small> : null}
      {address.data.last_change && !address.data.last_change.applied
        ? <small role="alert">上一次换到 <code>{address.data.last_change.public_host}</code> 没有成功：{address.data.last_change.error}</small> : null}
    </dd>;

  const version = update.isPending ? <dd><SkeletonText label="正在读取版本" width="10em" /></dd>
    : !update.data ? <dd>暂时读不到版本。<button type="button" className="quiet" onClick={() => void update.refetch()}>重新读取</button></dd>
    : local ? <dd><strong>OC {update.data.current_version ?? "—"}</strong><small>随 OC 应用一起更新，不需要单独操作。</small></dd>
    : <dd><strong>OC {update.data.current_version ?? "—"}</strong>
      <small role={update.data.phase === "failed" || update.data.phase === "rolled_back" ? "alert" : "status"}>{phaseText(update.data)}
        {update.data.updated_at ? ` · ${day(update.data.updated_at)} 检查` : ""}</small></dd>;

  const primary = <section className="oc-host-overview">
    <dl>
      <div className="oc-host-overview__row">
        <dt>位置</dt>{location}
        <span className="oc-host-overview__action">{!local && address.data?.managed && address.data.placement === "private-cloud" && !editing
          ? <button type="button" className="quiet" onClick={() => setEditing(true)}>修改访问地址</button> : null}</span>
      </div>
      {editing && address.data && !local ? <div className="oc-host-overview__inline"><AddressEditor address={address.data} onClose={() => setEditing(false)} /></div> : null}
      <div className="oc-host-overview__row">
        <dt>版本</dt>{version}
        <span className="oc-host-overview__action">{local
          ? <a href={APP_UPDATES_HREF} onClick={(event) => { event.preventDefault(); onNavigate(APP_UPDATES_HREF); }}>应用设置 ›</a> : null}</span>
      </div>
      {!local && update.data?.managed ? <div className="oc-host-overview__row">
        <dt>自动更新</dt>
        <dd><strong>{update.data.automatic ? "已开启 · 每 6 小时检查一次" : "未开启"}</strong>
          <small>更新时这台主机上的 OC 会短暂重启，所有连着它的电脑和 Agent 会断开几秒，然后自动恢复。新版本没通过健康检查会自动回到原版本。</small>
          {request.isError ? <small role="alert">没有成功提交检查，请稍后重试。</small> : null}</dd>
        <span className="oc-host-overview__action">{update.data.can_update
          ? <button type="button" disabled={busy || request.isPending} onClick={() => setConfirming(true)}>{busy ? "正在更新…" : "现在检查"}</button>
          : <small>需要管理员权限</small>}</span>
      </div> : null}
    </dl>
    {confirming ? <Dialog open role="alertdialog" className="oc-m6-member-reset-preview" title={`更新 ${place} 上的 OC？`}
      onOpenChange={(open) => { if (!open && !request.isPending) setConfirming(false); }}>
      <div><strong>更新 {place} 上的 OC？</strong>
        <p>会先检查官网有没有新版本；有的话下载、校验后切换。切换时这台主机会短暂重启，所有连着它的电脑和 Agent 会断开几秒，然后自动恢复。新版本没通过健康检查会自动回到原版本。</p>
        <p>这台电脑上的 OC 应用不会被更新。</p></div>
      <span><button type="button" disabled={request.isPending} onClick={() => setConfirming(false)}>取消</button>
        <button type="button" disabled={request.isPending} onClick={() => request.mutate()}>{request.isPending ? "正在提交…" : `更新 ${place} 上的 OC`}</button></span>
    </Dialog> : null}
  </section>;

  return <F10SettingsAdmission label="运行中心概览" route={{ canonicalHref: OVERVIEW_HREF, restorationKey: "host-overview-title" }}
    identity={<IdentityBand title="概览" meta={<span>{local ? "这台电脑" : host ?? "你自己的服务器"}</span>} />}
    primary={primary} />;
}
