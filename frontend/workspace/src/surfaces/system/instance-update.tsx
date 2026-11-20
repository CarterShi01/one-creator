import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { InstanceUpdate, InstanceUpdatePhase } from "@oc/contract/instance-update";
import { F10SettingsAdmission } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { queryKeys, systemApi, systemQueries } from "@/query";
import type { ReactNode } from "react";

const working = new Set<InstanceUpdatePhase>([
  "requested", "checking", "downloading", "preparing", "restarting", "rolling_back",
]);

function phaseText(update: InstanceUpdate): string {
  switch (update.phase) {
    case "requested": return "已提交，系统即将开始检查。";
    case "checking": return "正在检查官网签名版本…";
    case "downloading": return `正在后台下载并校验…${update.percent == null ? "" : ` ${update.percent}%`}`;
    case "preparing": return "新版本已验证，正在后台准备切换。";
    case "restarting": return "正在进行短暂切换和健康检查，页面可能暂时断开。";
    case "rolling_back": return "新版本没有通过健康检查，正在自动恢复。";
    case "rolled_back": return "新版本没有通过健康检查，已自动恢复到原版本。";
    case "failed": return update.error || "本次检查没有完成；当前版本未被替换。";
    case "ready": return update.updated ? "更新已完成并通过健康检查。" : "已检查，当前就是官网最新版本。";
    default: return "系统会在后台自动检查更新。";
  }
}

export function InstanceUpdateSurface({ navigation, canonicalHref }: { readonly navigation: ReactNode; readonly canonicalHref: string }) {
  const client = useQueryClient();
  const query = useQuery(systemQueries.update());
  const request = useMutation({
    mutationFn: systemApi.requestUpdate,
    onSuccess: (value) => client.setQueryData(queryKeys.system.update(), value),
  });
  const frame = (primary: ReactNode, meta: ReactNode, evidence?: ReactNode) => <F10SettingsAdmission label="版本更新"
    route={{ canonicalHref, restorationKey: "instance-update-title" }}
    identity={<IdentityBand eyebrow="System · Update" title="版本更新" meta={meta} />}
    tertiaryNavigation={navigation} primary={primary} evidence={evidence} />;

  if (query.isPending) return frame(<section className="oc-m6-address" role="status"><p>正在读取版本状态…</p></section>, <span>读取中</span>);
  if (query.isError && query.data === undefined) return frame(<section className="oc-m6-address" role="alert"><p>没有读到版本状态。</p><button type="button" onClick={() => void query.refetch()}>重新读取</button></section>, <span>读取失败</span>);
  const update = query.data;
  const busy = working.has(update.phase);
  return frame(<section className="oc-m6-address" id="instance-update-title" tabIndex={-1}>
    <header><h2>云端 OC 自动保持最新</h2><p>安装时的一次系统授权已经交给受限更新器；以后不需要登录服务器或再次输入 sudo。</p></header>
    <dl>
      <dt>当前版本</dt><dd>{update.current_version ?? "未知"}</dd>
      <dt>自动检查</dt><dd>{update.automatic ? "已开启 · 每 6 小时（错峰执行）" : "未开启"}</dd>
      <dt>更新来源</dt><dd>仅 OC 官网；发布签名、文件大小和 SHA-256 全部通过后才会切换。</dd>
    </dl>
    <p role={update.phase === "failed" || update.phase === "rolled_back" ? "alert" : "status"}>{phaseText(update)}</p>
    {request.isError ? <p role="alert">没有成功提交更新请求，请稍后重试。</p> : null}
    {update.can_update ? <button type="button" disabled={busy || request.isPending}
      onClick={() => request.mutate()}>{busy || request.isPending ? "更新流程进行中…" : "立即检查并更新"}</button>
      : <p>只有 OC 管理员可以立即触发检查；后台自动更新不受影响。</p>}
    <p className="oc-m6-address-note">下载和校验期间 OC 保持在线；只有切换版本时会短暂重启。健康检查失败会自动回到原版本。</p>
  </section>,
  <span>{update.current_version ? `OC ${update.current_version}` : "云端 OC"} · {busy ? "更新中" : "自动更新已开启"}</span>,
  <EvidenceFooter {...(update.updated_at ? { observedAt: update.updated_at } : {})} items={[{ label: "权限", value: "首次安装时一次授权" }, { label: "信任", value: "固定官网 + 发布公钥" }, { label: "失败策略", value: "健康检查 + 自动回滚" }]} />);
}
