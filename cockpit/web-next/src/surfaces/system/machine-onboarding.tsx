import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RuntimeOnboarding } from "@oc/contract/runtime-onboarding";
import { F10SettingsAdmission } from "@/floorplans";
import { systemQueries } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { EvidenceFooter, IdentityBand } from "@/ui";
import "./machine-onboarding.css";

const labels = {
  ready: "检查通过", "binary-missing": "缺少程序", "needs-auth": "需要登录",
  "version-too-low": "版本过低", unknown: "尚未确认",
};
const remedies = {
  ready: "Host 在线时可使用；不代表已经产生对话。",
  "binary-missing": "在运行 Host 的系统用户下安装这个 Agent，并确认 Host 的 PATH 能找到它。",
  "needs-auth": "在运行 Host 的系统用户下完成 Agent 登录或配置模型凭据，再刷新检查。",
  "version-too-low": "更新这台机器上的 Agent；不要只更新 Cockpit。",
  unknown: "Omnigent 尚未确认可用。检查该机器的 Agent、登录状态和 Host 环境。",
};

function CopyCommand({ command, label }: { command: string | null; label: string }) {
  const [message, setMessage] = useState("");
  if (!command) return <p role="status">管理员尚未配置公开接入地址，暂时无法生成命令。</p>;
  return <div className="oc-machine-command"><code>{command}</code><button type="button" onClick={() => {
    void getPlatformBridge().copyText(command).then(() => setMessage("已复制"), () => setMessage("复制失败，请手动选中命令复制"));
  }}>{label}</button><span role="status">{message}</span></div>;
}

function HostReadiness({ host }: { host: RuntimeOnboarding["hosts"][number] }) {
  return <article className="oc-machine-host" aria-label={host.name ?? host.ref}>
    <header><h3>{host.name ?? host.ref}</h3><span data-online={host.online === true}>{host.online === true ? "在线" : host.online === false ? "离线" : "在线状态未知"}</span></header>
    <code>{host.ref}</code>
    <p>{host.machine_ref ? `OC Machine：${host.machine_ref}` : "尚未关联 OC Machine；不影响手动会话接入。"}</p>
    {host.online !== true ? <p className="oc-machine-warning">当前不可用。先在这台机器运行连接命令，或检查网络和 Host 服务。下列检查可能是上次在线时的结果。</p> : null}
    {!host.checks.length ? <p>Host 尚未报告 Agent 检查结果；这不代表已安装的 Agent 全部可用。</p> : <ul className="oc-machine-checks">
      {host.checks.map((check) => <li key={check.harness}><div><strong>{check.harness}</strong><span data-usable={check.usable}>{check.usable ? "可用" : labels[check.state]}</span></div><p>{remedies[check.state]}</p></li>)}
    </ul>}
  </article>;
}

export function MachineOnboarding() {
  const query = useQuery(systemQueries.onboarding());
  const data = query.data;
  // Refetch failure must not keep presenting a stale green inventory as live.
  const available = !query.isError && data?.availability === "available";
  return <F10SettingsAdmission label="接入开发机器" route={{ canonicalHref: "/?v=onboarding", restorationKey: "machine-connection-title" }}
    identity={<IdentityBand eyebrow="System · Machines" title="把开发机器接进来" meta={<span>先接入机器，再开始对话。无需先建项目或任务。</span>} actions={<button type="button" disabled={query.isFetching} onClick={() => void query.refetch()}>{query.isFetching ? "正在检查…" : "刷新接入状态"}</button>} />}
    primary={<div className="oc-machine-onboarding" id="machine-connection-title" tabIndex={-1}>
      <section className="oc-machine-guide" aria-label="机器接入步骤">
        <p>在你平时开发的系统用户下执行，不要用 root 代装。当前引导面向 Linux / macOS；Windows 请在 WSL 内接入。</p>
        <section><h2>1 · 安装 OC Client</h2><p>只做一次。按提示登录 OC 账号。只有 Pi、暂时没有任何 Agent，也可以安装成功。</p>
          <CopyCommand command={data?.setup.bootstrap_command ?? null} label="复制安装命令" />
          <p>安装收据保存在这台机器。Cockpit 不会把签发访问钥匙当成安装成功。</p></section>
        <section><h2>2 · 连接这台机器</h2><p>需要 Node.js 22+；首次安装 Omnigent 还需要 uv。已有 Omnigent 会被保留，不会覆盖它的安装或对话。</p>
          <CopyCommand command={data?.setup.connect_command ?? null} label="复制连接命令" />
          <p>登录时选择与 Cockpit 相同的账号。已有反向隧道的机器，请使用其可达的 Omnigent 地址，不要为了这一步改动隧道。</p></section>
        <details><summary>为什么裸跑 Pi / Codex 后，面板不一定看得到？</summary><p>OC 的 MCP 接口和 Omnigent 会话接入是两件事。只有经 Omnigent 管理的会话才能可靠地双向操作；扫描到程序或历史文件，不等于接管正在运行的 CLI。本步先确认机器和 Agent 可用，下一步再验收原生 CLI 会话接入。</p></details>
      </section>
      <section className="oc-machine-inventory" aria-label="机器与 Agent 检查结果"><h2>3 · 确认机器和 Agent</h2>
        <p>每 10 秒自动检查，也可以手动刷新。不依赖 Task、Runner 或 Prefect。</p>
        <aside className="oc-machine-warning"><h3>当前显示 OC 后台可见的机器</h3><p>OC 后台使用配置的 Omnigent 凭据，并非当前浏览器登录。你的机器可能已经接入，但不在这个列表里；账号一致性尚需核对。</p>
          {data?.setup.provider_url ? <a href={data.setup.provider_url} target="_blank" rel="noopener noreferrer">打开 Omnigent 核对自己的机器 ↗</a> : null}</aside>
        {query.isPending ? <p role="status">正在读取接入状态…</p> : !available ? <div role="alert" className="oc-machine-warning"><h3>暂时无法确认接入状态</h3><p>请检查当前账号的执行基础设施权限、OC 服务和 Omnigent 连接。不会把读取失败显示为“没有机器”。</p><button type="button" onClick={() => void query.refetch()}>重新检查</button></div>
          : !data.hosts.length ? <div className="oc-machine-empty"><h3>OC 后台暂时看不到机器</h3><p>这不等于安装或接入失败。先在 Omnigent 核对自己的机器，再检查服务地址、账号，以及运行 Host 的系统用户。</p></div>
          : data.hosts.map((host) => <HostReadiness key={host.ref} host={host} />)}
      </section>
    </div>}
    evidence={<EvidenceFooter {...(data?.observed_at ? { observedAt: data.observed_at } : {})} items={[{ label: "状态来源", value: "OC 配置的 Omnigent 凭据" }, { label: "Machine 关联所属 OC 身份", value: data?.owner_ref ?? "尚未确认" }, { label: "任务要求", value: "无" }]} />} />;
}
