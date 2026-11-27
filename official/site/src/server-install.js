import { bi, escapeHtml } from "./bilingual.js";
import {
  advanceJourney, cloudPlatforms, cloudProviders, connectionLinks, createJourney, deploymentFailures,
  deploymentStages, journeyStorageKey, normalizePublicHost, reachabilityCommand, readJourney, restoreCommand,
  shellQuote, validateCloudPlan,
} from "./private-cloud.js";

const schema = "oc.server-acquisition/2";
const origins = new Set(["https://oc.enjoyapier.cloud"]);
const digest = /^[a-f0-9]{64}$/;
const isDigest = (value) => typeof value === "string" && digest.test(value);
const platforms = cloudPlatforms;

// The catalog is produced by deployment/native/release.py from one publicly
// verified, signed runtime release. install.sh downloads the pinned runtime
// archive itself, so the command carries no version or checksum.
export function validateServerCatalog(value) {
  if (!value || value.schema !== schema || !["available", "unavailable"].includes(value.status) ||
      !origins.has(value.official_origin)) {
    throw new Error("Invalid Linux server catalog");
  }
  if (value.status === "unavailable") {
    if (typeof value.reason !== "string" || !value.reason || value.reason.length > 4096 || value.command !== null ||
        value.version !== null || value.release_id !== null || value.manifest !== null ||
        value.signature !== null || value.runtime !== null || value.bootstrap !== null) {
      throw new Error("Unavailable server catalog cannot advertise an installer");
    }
    return value;
  }
  if (!/^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/.test(value.version) || value.reason !== null ||
      typeof value.version !== "string" || value.version.length > 80 ||
      typeof value.release_id !== "string" || value.release_id.slice(0, -13) !== value.version ||
      !/-[0-9a-f]{12}$/.test(value.release_id) ||
      value.command !== `curl -fsSL ${value.official_origin}/install.sh | sudo bash` ||
      !isDigest(value.manifest?.sha256) || !isDigest(value.bootstrap?.sha256) ||
      !Number.isSafeInteger(value.bootstrap.size) || value.bootstrap.size <= 0 || value.bootstrap.size > 64 * 1024 ||
      !value.runtime || Object.keys(value.runtime).sort().join(",") !== [...platforms].sort().join(",")) {
    throw new Error("Invalid verified Linux installation metadata");
  }
  const base = `${value.official_origin}/releases/native/${value.version}/`;
  const files = [
    [value.manifest.url, "release.json"],
    [value.signature?.url, "release.json.sig"],
    ...platforms.map((platform) => [value.runtime[platform]?.url, `oc-runtime-${value.version}-${platform}.tar.xz`]),
  ];
  for (const [url, filename] of files) {
    if (url !== `${base}${filename}`) throw new Error("Linux files must use the immutable official publication");
  }
  for (const platform of platforms) {
    const artifact = value.runtime[platform];
    if (!isDigest(artifact.sha256) || !Number.isSafeInteger(artifact.size) || artifact.size <= 0) {
      throw new Error("Invalid verified Linux runtime metadata");
    }
  }
  return value;
}

export function serverCatalogBinding(catalog) {
  validateServerCatalog(catalog);
  return JSON.stringify(catalog.status === "available" ? [
    schema, catalog.status, catalog.official_origin, catalog.version, catalog.release_id, catalog.command,
    catalog.manifest.url, catalog.manifest.sha256, catalog.signature.url,
    ...platforms.map((platform) => [platform, catalog.runtime[platform].url,
      catalog.runtime[platform].sha256, catalog.runtime[platform].size]),
    catalog.bootstrap.sha256, catalog.bootstrap.size,
  ] : [schema, catalog.status, catalog.official_origin]);
}

export function buildServerInstallCommand(catalog, value) {
  validateServerCatalog(catalog);
  if (catalog.status !== "available") throw new Error("catalog_unavailable");
  const plan = validateCloudPlan(value);
  // Keep the trailing newline bytes in the shell variable: command substitution
  // would otherwise strip them and make a valid bootstrap fail its pinned hash.
  return `(
  set -eu
  bootstrap="$(curl --fail --show-error --silent --proto '=https' --tlsv1.2 --connect-timeout 15 --max-time 120 --max-filesize ${catalog.bootstrap.size} ${shellQuote(`${catalog.official_origin}/install.sh`)} && printf '.')"
  bootstrap="\${bootstrap%.}"
  [ "$(printf '%s' "$bootstrap" | sha256sum --binary)" = ${shellQuote(`${catalog.bootstrap.sha256} *-`)} ] || { printf '%s\\n' 'Installer checksum mismatch. Stop and reload the official page; do not bypass this check.' >&2; exit 1; }
  printf '%s' "$bootstrap" | sudo bash -s -- --host ${shellQuote(plan.host)}
)`;
}

const notPublished = bi("The server version is not published yet. Please check back soon.",
  "服务器版本尚未发布，请稍后再来。");

const stageNames = {
  prepare: ["Prepare", "准备机器"], install: ["Install", "执行安装"], reach: ["Check HTTPS", "检查可达"],
  claim: ["Claim", "认领归属"], connect: ["Connect", "连接客户端"], maintain: ["Update & recover", "更新与恢复"],
};
const text = (pair) => bi(...pair);
const nextButton = (stage, en, zh) =>
  `<button class="btn btn-primary" type="button" data-server-next="${stage}">${bi(en, zh)}</button>`;
const codeBlock = (name, content = "") => `<div class="command" data-server-block="${name}"${content ? "" : " hidden"}><code data-server-code="${name}">${escapeHtml(content)}</code><button class="btn btn-ghost btn-sm" type="button" data-server-copy="${name}" disabled>${bi("Copy", "复制")}</button></div>`;

function renderPreparation(available) {
  return `<fieldset class="server-options"><legend>${bi("Deployment path", "部署路径")}</legend>
    <label><input type="radio" name="server-path" value="existing" data-server-path checked>${bi("I have a machine (main path)", "已有机器（主线）")}</label>
    <label><input type="radio" name="server-path" value="template" data-server-path>${bi("Cloud deployment templates (later)", "云厂商部署模板（后续）")}</label>
  </fieldset>
  <fieldset class="server-options"><legend>${bi("Where is your machine?", "你的机器在哪里？")}</legend>
    ${Object.entries(cloudProviders).map(([id, provider]) => `<label><input type="radio" name="server-provider" value="${id}" data-server-provider${id === "tencent" ? " checked" : ""}>${bi(provider.en, provider.zh)}</label>`).join("")}
  </fieldset>
  <p class="fine" data-server-guide></p>
  <div data-server-template hidden><p>${bi("Provider templates, marketplace images and cloud APIs are not released. This page does not create, buy or remotely log into a machine. You can prepare a VM in your own cloud account using the official guide above, then use the same native installer below.",
    "尚未发布云厂商模板、市场镜像或云 API。本页不会创建、购买或远程登录机器。可先按上面的官方指南，在自己的云账号准备机器，再使用同一份原生安装器。")}</p>
    <button class="btn btn-ghost" type="button" data-server-use-existing>${bi("My machine is ready — use the main path", "机器已就绪，回到主线")}</button></div>
  <form data-server-prepare novalidate>
    <label class="server-field" for="server-platform">${bi("Machine system and CPU", "机器系统与 CPU")}
      <select id="server-platform" data-server-platform>
        <option value="">Choose / 请选择</option><option value="linux-x86_64">Linux + systemd · x86-64</option>
        <option value="linux-arm64">Linux + systemd · ARM64</option><option value="unsupported">Other / unknown · 其他或不确定</option>
      </select>
    </label>
    <p class="fine">${bi("Check on the machine with <code>uname -s; uname -m; systemctl --version</code>. Only the two Linux targets in this release are supported; not Windows, macOS or container-only hosting.",
      "在机器执行 <code>uname -s; uname -m; systemctl --version</code> 核对。仅支持本次发行的两个 Linux 目标，不在 Windows、macOS 或仅容器托管环境试装。")}</p>
    <label class="server-field" for="server-host">${bi("Public IPv4 or DNS name", "公网 IPv4 或 DNS 名")}
      <input id="server-host" type="text" data-server-host maxlength="1024" autocomplete="off" autocapitalize="none" spellcheck="false" aria-describedby="server-host-help server-input-error">
    </label>
    <p class="fine" id="server-host-help">${bi("Enter only the address, without https://, a port or a path. A domain is optional. For DNS, point its A record at this machine first. IPv6 and private-only addresses are not supported by this public certificate path.",
      "只填地址，不含 https://、端口或路径。域名可选；使用 DNS 时先将 A 记录指向这台机器。此公网证书路径暂不支持 IPv6 或仅私网地址。")}</p>
    <details class="download-integrity"><summary>${bi("Before installing", "安装前准备")}</summary>
      <ul class="plain-list">
        <li>${bi("Use a machine you administer with sudo, systemd, curl, sha256sum, tar and xz. Leave disk space for the runtime, your data and backups; check actual capacity rather than assuming a minimum is sufficient.",
          "使用自己有 sudo 管理权的机器，具备 systemd、curl、sha256sum、tar、xz。为运行时、业务数据和备份留磁盘空间，不把最低容量当作足够保证。")}</li>
        <li>${bi("Allow inbound TCP 80/443 in both the cloud security group and OS firewall. Reserve those listeners for the bundled Caddy. Do not expose 8787 or 8443; restrict SSH to your management network.",
          "云安全组和系统防火墙分别放行入站 TCP 80/443，并把监听端口留给内置 Caddy。不要暴露 8787 或 8443；SSH 限制到管理网络。")}</li>
        <li>${bi("The VM needs outbound HTTPS to official releases, account sign-in and the certificate authority, working DNS and a correct clock. Cloud region, public access rules and IP certificate issuance still need acceptance on your test machine.",
          "机器需能出站 HTTPS 访问官方发行、身份服务和证书机构，DNS 和时间正常。云地域、公网访问规则与 IP 证书签发仍须在测试机验收。")}</li>
        <li>${bi("If OC is already installed, check its status and address first. Re-running does not reset it or change its address; use address/update recovery instead. Back up existing data before maintenance.",
          "已有 OC 时先查 status 和 address；重跑不会重置实例或改地址，应使用换址/更新恢复流程。维护前备份已有数据。")}</li>
      </ul>
    </details>
    <label class="server-check"><input type="checkbox" data-server-prepared>${bi("I control this machine and have checked the requirements above.", "我管理这台机器，已核对以上准备条件。")}</label>
    <p id="server-input-error" class="server-error fine" data-server-input-error role="alert"></p>
    <div class="server-actions"><button class="btn btn-primary" type="submit" data-server-generate disabled>${bi("Generate my installation steps", "生成我的安装步骤")}</button>
      <button class="btn btn-ghost" type="submit" data-server-resume>${bi("Already installed — resume checks, do not reinstall", "已安装过，继续检查而非重装")}</button></div>
  </form>
  ${available ? "" : `<p class="fine">${bi("Preparation is available, but no executable installer is offered until an approved release is published.", "可以先准备机器；获批发行物发布前不提供可执行安装命令。")}</p>`}`;
}

function renderStages(available) {
  return `${available ? `<section data-server-stage="install" hidden>
    <h4>${bi("Run on your own Linux machine", "在你自己的 Linux 机器执行")}</h4>
    <p>${bi("Paste this entire block into Bash on the target machine. It pins the bootstrap checksum before sudo and passes your chosen host explicitly. The native installer then checks the pinned runtime archive. Do not remove any verification step.",
      "在目标机器的 Bash 粘贴整个命令块。它先核对安装器摘要，再 sudo 执行，并明确传入你选择的 host。原生安装器继续校验固定 runtime 归档；不要移除任何校验。")}</p>
    <div class="command" data-server-block="install" hidden><code data-server-command data-server-code="install"></code><button class="btn btn-ghost btn-sm" type="button" data-server-copy="install" disabled>${bi("Copy", "复制")}</button></div>
    <p class="fine">${bi("Download → checksum → initialize → start → wait for claim. Download interruption retains its partial archive; repeat this same verified block. Once installed, use the commands below to continue instead of reinstalling. The terminal may wait for account claim — leave it running or resume with finish-setup.",
      "下载 → 校验 → 初始化 → 启动 → 等待认领。下载中断会保留归档进度，可重跑同一校验命令块；安装完成后用下方命令继续，不必重装。终端可能正在等待认领，可保留运行，或之后用 finish-setup 继续。")}</p>
    ${codeBlock("diagnose", "sudo contextoctopus status && sudo contextoctopus doctor")}
    ${nextButton("install", "Installer reached start / claim — check reachability", "安装已到启动/认领阶段，检查可达性")}
  </section>` : ""}
  <section data-server-stage="reach" hidden>
    <h4>${bi("Service, TLS and external reachability are separate checks", "服务、TLS 与外部可达分开检查")}</h4>
    <p>${bi("Run status/doctor on the VM. On another computer or network, run the HTTPS check below and inspect a successful health response from your OC. It must use a trusted certificate for exactly your host, with no warning or -k. An internal health check or a running process is not proof of public reachability.",
      "在云机器运行 status/doctor，再从另一台电脑或网络运行下面的 HTTPS 检查，核对是自己 OC 的成功健康响应。必须是与你的 host 匹配的可信证书，无证书警告且不加 -k。内部健康或进程运行不等于公网可达。")}</p>
    ${codeBlock("health")}
    <p class="fine"><a data-server-health target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">${bi("Open this OC's health endpoint (your browser connects directly)", "打开此 OC 的健康入口（浏览器直接连接）")}</a></p>
    <p class="fine">${bi("The existing edge requests short-lived certificates for public IPv4 and automatic HTTPS for DNS. IP issuance/renewal in your cloud region has not been proved by this website; do not switch to a domain merely to hide a failed IP test.",
      "现有 edge 为公网 IPv4 申请短期证书，为 DNS 使用自动 HTTPS。本站未证明你所在云地域的 IP 签发/续签已通过；不要仅用换域名掩盖 IP 路径测试失败。")}</p>
    ${nextButton("reach", "I checked trusted HTTPS and health from another device", "我已从其他设备核对可信 HTTPS 与健康响应")}
  </section>
  <section data-server-stage="claim" hidden>
    <h4>${bi("Claim using the link printed by this machine", "使用这台机器输出的链接认领")}</h4>
    <p>${bi("Run finish-setup if the terminal is no longer waiting. Open its current official /account#claim=… link on your everyday computer, sign in and compare the security-code prefix with the terminal before confirming. Do not paste a claim code, token or server key into this guide.",
      "终端已退出等待时运行 finish-setup。在日常电脑打开它当前输出的官方 /account#claim=… 链接，登录后核对终端安全码前缀，再确认归属。不要在本向导粘贴认领码、令牌或服务器密钥。")}</p>
    ${codeBlock("claim", "sudo contextoctopus finish-setup")}
    <p class="fine">${bi("An expired link is replaced by finish-setup; interruption does not undo the installation. If already owned, use the original owning account or an authorized recovery route — never delete identity files to force a new owner. Confirm the terminal reports ready_for_login.",
      "链接过期时由 finish-setup 换新；中断不会撤销安装。已有归属时使用原归属账号或授权恢复，不删除身份文件强行换 Owner。确认终端返回 ready_for_login。")}</p>
    <p class="fine"><a href="/account">${bi("Open My OC (not a replacement for the current claim link)", "打开我的 OC（不能代替当前认领链接）")}</a></p>
    ${nextButton("claim", "Account and terminal both confirm ownership", "官方账号与终端均已确认归属")}
  </section>
  <section data-server-stage="connect" hidden>
    <h4>${bi("Connect to your instance, then authenticate there", "连接自己的实例，再完成实例认证")}</h4>
    <p>${bi("Official account sign-in and a claim do not mean this client is signed into the instance. Open the OC app with the exact origin below, or choose Connect an existing OC and paste it. Complete the instance's own device/PKCE sign-in; check your instance before creating work.",
      "官方账号登录、认领成功不等于此客户端已登录实例。用下方链接把准确 origin 带入 OC 应用，或选择「连接已有 OC」粘贴地址，再完成实例自己的设备/PKCE 登录；创建工作前核对实例。")}</p>
    ${codeBlock("origin")}
    <div class="server-actions"><a class="btn btn-primary" data-server-client>${bi("Open in the OC app", "在 OC 应用打开")}</a>
      <a class="btn btn-ghost" data-server-login target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">${bi("Sign into this OC in the browser", "在浏览器登录此 OC")}</a></div>
    <p class="fine">${bi('No app? <a href="#downloads">Download it</a>. A phone connects directly to your HTTPS OC; the official site is not a private-data proxy.',
      '尚未安装应用？<a href="#downloads">先下载</a>。手机直接连接你的 HTTPS OC；官网不是私有数据代理。')}</p>
    ${nextButton("connect", "I signed in and read data from the intended OC", "我已登录并回读目标 OC 数据")}
  </section>
  <section data-server-stage="maintain" hidden>
    <h4>${bi("Keep a recoverable, observable instance", "保持可恢复且状态可查")}</h4>
    <p>${bi("The native updater checks signed official releases on a timer; an authorized manager can also request an update in Version updates. For recovery, the administrator command below uses the same fixed official source, not a cloud API. Schedule a maintenance window and make a usable backup first.",
      "原生 updater 会定时检查官方签名发行；有权限的管理员也可在「版本更新」请求更新。恢复时，下方管理员命令使用同一个固定官方来源，不是云 API。先安排维护窗口并保有可用备份。")}</p>
    ${codeBlock("backup", "sudo contextoctopus backup")}
    <p class="fine">${bi("Save the returned archive path and release ID. This ZIP includes instance identity/secrets and selected config/data/state, is not encrypted and is on the same disk by default. Copy it to user-controlled protected off-machine storage and test restoration on an isolated second machine. Runtime, external workspaces/Agent state and official account data need separate coverage.",
      "保存返回的归档路径与 release ID。ZIP 含实例身份/秘密及选定 config/data/state，未加密且默认同盘。请另存用户控制的受保护异机副本，并在隔离的第二台机器恢复演练；runtime、外部工作目录/Agent 状态和官方账户数据需另备。")}</p>
    ${codeBlock("update", "sudo contextoctopus update && sudo contextoctopus status")}
    <p class="fine">${bi("After updating, check the actual release, ready status, trusted HTTPS and business-data readback. A failed start may roll the binary back; data rollback depends on the matching pre-update backup and a successful restore. A download, rollback message or old registration is not enough.",
      "更新后核对实际 release、ready 状态、可信 HTTPS 和业务数据回读。启动失败可能回退程序；数据回退依赖匹配的 pre-update 备份且恢复成功。仅下载完成、回退提示或旧登记都不够。")}</p>
    <details class="download-integrity"><summary>${bi("Restore a backup (replaces current instance data)", "恢复备份（会替换当前实例数据）")}</summary>
      <p>${bi("The server restore command stops and restarts the service. First preserve a fresh backup and the runtime needed by this archive. Keep the pre-restore copy. On another machine isolate the original instance first: a restored identity must not run twice. After migration, change the address explicitly and reconnect clients.",
        "服务器恢复命令会停止并重启服务。先另存新备份及与归档兼容的 runtime，保留 pre-restore 副本。在异机恢复前先隔离原实例，同一恢复身份不能双活；迁移后显式改地址并重连客户端。")}</p>
      <label class="server-field" for="server-archive">${bi("Absolute path to your existing .zip backup on the VM", "云机器上已有 .zip 备份的绝对路径")}<input id="server-archive" data-server-archive type="text" maxlength="1024" autocomplete="off" spellcheck="false"></label>
      <label class="server-check"><input type="checkbox" data-server-restore-confirm>${bi("I preserved the current state and planned downtime; generate a destructive restore command.", "我已保全现状并安排停机，生成会替换数据的恢复命令。")}</label>
      <p class="fine" data-server-restore-status role="status"></p>${codeBlock("restore")}
      <p class="fine">${bi("A successful command is not acceptance: recheck HTTPS, ownership, projects and key data. On failure retain the archive and pre-restore state; do not delete the instance or rerun destructive commands blindly.",
        "命令成功不等于验收：重新核对 HTTPS、归属、项目及关键数据。失败时保留归档和 pre-restore 旧状态，不删除实例或盲目重复破坏性命令。")}</p>
    </details>
    <details class="download-integrity"><summary>${bi("Address correction and removal", "改地址与卸载")}</summary>
      <p>${bi("Changing this guide does not change the running server. To correct the address on the server:", "修改本向导不会修改正在运行的服务器。要在服务器纠正地址：")}</p>
      ${codeBlock("address")}
      <p>${bi("Changing origin restarts access and requires clients/Agents to reconnect. Uninstall defaults to keeping instance data; account unlinking is not disk erasure:", "换 origin 后访问会重启，客户端/Agent 需要重连。卸载默认保留实例数据；账号解绑不是磁盘擦除：")}</p>
      ${codeBlock("uninstall", "sudo contextoctopus uninstall --confirm")}
    </details>
  </section>`;
}

const recovery = {
  download_failed: ["Download interrupted", "下载中断", "Retry the same verified block; the native archive download resumes. Check outbound HTTPS, disk space and the system clock. Do not switch to an unofficial mirror.", "重跑同一校验命令块，原生归档下载会续传；检查出站 HTTPS、磁盘和时间。不切到非官方镜像。"],
  installer_mismatch: ["Installer checksum mismatch", "安装器摘要不匹配", "Nothing from that bootstrap should be executed. Reload the official page to obtain a matching release; never remove the hash check or run the downloaded body manually.", "不要执行该安装器正文。刷新官网取得匹配发行；绝不删除摘要校验或手动执行未验证正文。"],
  service_failed: ["Service did not start", "服务未就绪", "On the VM run sudo contextoctopus status, doctor and logs. Check architecture, capacity and port conflicts. If the command was never installed, retain installer output and retry the verified block after fixing prerequisites. Preserve existing data.", "在机器运行 sudo contextoctopus status、doctor、logs，查架构、容量和端口冲突。若管理命令尚未装好，保留安装输出，修复前提后重跑校验命令块；保留已有数据。"],
  https_unreachable: ["HTTPS unreachable", "HTTPS 不可达", "Keep this stage. Compare contextoctopus address with the intended origin; check cloud security group and OS firewall separately for TCP 80/443, DNS/NAT and existing listeners. Test from another network.", "停在当前阶段。比对 contextoctopus address 与目标 origin；分别查安全组、系统防火墙 TCP 80/443、DNS/NAT 和已有监听，再从另一网络测试。"],
  certificate_pending: ["Certificate missing / untrusted", "证书未签发或不可信", "Inspect sudo contextoctopus logs edge; check the clock, CA reachability, host and ports. Public IPv4 uses the existing shortlived profile and needs a real issuance/renewal test. Never use -k or accept a warning as success.", "检查 sudo contextoctopus logs edge、时间、CA 网络、host 与端口。公网 IPv4 复用 shortlived profile，需真实签发/续签验证。不加 -k，不把证书警告当成功。"],
  address_mismatch: ["Wrong instance address", "实例地址不符", "Do not reinstall. Check sudo contextoctopus address and back up first; use the address command for the confirmed host. Changing this form alone cannot reconfigure the VM. Recheck TLS and reconnect devices.", "不要重装。先查 sudo contextoctopus address 并备份，再用 address 命令改到已确认 host；只改表单不会改机器。之后重新核对 TLS 并重连设备。"],
  official_unavailable: ["Official sign-in / claim unavailable", "官方身份或认领不可达", "Existing local data remains on your VM. Check outbound account connectivity and retry sudo contextoctopus finish-setup later. Do not delete the instance or upload its secrets.", "已有本地数据仍在云机器。检查身份服务出站网络，稍后重试 sudo contextoctopus finish-setup。不删除实例，不上传秘密。"],
  claim_expired: ["Claim expired / interrupted", "认领过期或中断", "Run sudo contextoctopus finish-setup for the current link and compare its security code. Sign into the intended official account; no reinstall is needed.", "运行 sudo contextoctopus finish-setup 获取当前链接并核对安全码；登录目标官方账号，无需重装。"],
  already_owned: ["Instance already owned", "实例已有归属", "Use the original owner account or the documented authorized account-recovery route. Do not delete identity files, force a new claim or start a restored duplicate instance.", "使用原 Owner 账号或有授权的账号恢复途径；不删除身份文件、不强行换绑、不启动相同身份的恢复副本。"],
  client_auth: ["Client cannot sign in", "客户端无法登录", "Check the exact HTTPS origin and client/server compatibility, then repeat the instance's own sign-in. Official website sign-in does not grant an instance session. Do not clear server data.", "核对准确 HTTPS origin 与客户端/服务端兼容性，再走实例自己的登录；官网登录不授予实例会话。不清除服务端数据。"],
  update_failed: ["Update failed / rolled back", "更新失败或回退", "Read sudo contextoctopus status and logs plus the version-update receipt. Confirm the current release and data. A binary rollback is not data recovery; verify a matching pre-update archive before any restore.", "读 sudo contextoctopus status、logs 与版本更新回执，确认实际 release 和数据。程序回退不是数据恢复；任何恢复前先核对匹配的 pre-update 归档。"],
  backup_failed: ["Backup failed", "备份失败", "Check free space, write permissions and the backup error. Keep previous successful archives. Do not update or restore based on a .partial file; verify a successful archive off-machine first.", "查可用空间、写权限和备份错误，保留旧成功归档。不依赖 .partial 文件更新或恢复，先验证成功的异机副本。"],
  restore_failed: ["Restore failed / data needs checking", "恢复失败或数据待核对", "Preserve the archive and pre-restore state. Check path/digest, service-account read access, compatible runtime, service status and ownership before retrying. Isolate duplicate identities; only data readback can complete recovery.", "保留归档和 pre-restore 旧状态；重试前查路径/摘要、服务账号读权限、runtime 兼容、服务状态及归属。隔离重复身份，业务回读后才算恢复完成。"],
  catalog_changed: ["Release changed since this browser record", "浏览器记录后发行已变更", "Your VM was not changed. Check its actual status and address; installed instances should use the signed updater, not reinstall to chase this page. Generate fresh steps only for a new installation.", "云机器未被本站修改。先核对实际 status 和 address；已安装实例使用签名 updater，不为追随网页而重装。仅新装时重新生成步骤。"],
};

export function renderServerInstall(catalog) {
  validateServerCatalog(catalog);
  const available = catalog.status === "available";
  return `<div class="server-install" data-server-install data-server-catalog="${escapeHtml(serverCatalogBinding(catalog))}">
    <p class="fine">${bi("BYOC means the whole private OC instance runs on a VM you own and administer — not local Agent hosting. The official site supplies guidance, signed releases and account claim, not cloud purchasing or managed operations. Never provide AK/SK or a long-lived SSH private key here.",
      "BYOC 是把完整私有 OC 实例部署到自己拥有并管理的云机器，不是本机 Agent 托管。官网提供指引、签名发行与账号认领，不代购云资源或默认代运维；不要在此提供 AK/SK 或长期 SSH 私钥。")}</p>
    <p class="server-status fine" data-server-status role="status">${available ? bi("Confirming the approved server release…", "正在确认获批服务器发行…") : notPublished}</p>
    <button class="btn btn-ghost btn-sm" type="button" data-server-retry>${bi("Recheck official release", "重新检查官方发行")}</button>
    <ol class="server-stages" aria-label="Deployment / 部署阶段">${deploymentStages.map((stage, index) => `<li data-server-step="${stage}"><span>${index + 1}. ${text(stageNames[stage])}</span></li>`).join("")}</ol>
    <p class="fine" data-server-progress role="status">${bi("This is a guide, not remote monitoring. Progress is your own checklist; the site never probes your VM or verifies a claim for you.", "这是向导而非远程监控。进度是你的自查记录；本站不会探测机器或代你验证认领。")}</p>
    <p class="fine" data-server-origin></p>
    <section data-server-stage="prepare">${renderPreparation(available)}</section>
    ${renderStages(available)}
    <div class="server-actions"><button class="btn btn-ghost btn-sm" type="button" data-server-back hidden>${bi("Previous stage", "上一步")}</button>
      <button class="btn btn-ghost btn-sm" type="button" data-server-edit hidden>${bi("Edit machine / host", "修改机器/host")}</button>
      <button class="btn btn-ghost btn-sm" type="button" data-server-clear>${bi("Clear this browser's progress", "清除此浏览器进度")}</button></div>
    <details class="download-integrity" data-server-recovery><summary>${bi("Something failed — recover here without reinstalling", "遇到失败：在此恢复，不用从头重装")}</summary>
      <label class="server-field" for="server-failure">${bi("Failure to investigate (does not mark a stage successful)", "要排查的失败（不会标记步骤成功）")}<select id="server-failure" data-server-failure><option value="">Choose / 请选择</option>${deploymentFailures.map((failure) => `<option value="${failure}">${escapeHtml(recovery[failure][0])} · ${escapeHtml(recovery[failure][1])}</option>`).join("")}</select></label>
      <p class="fine" data-server-recovery-text role="status"></p>
    </details>
    <p class="fine">${bi("Only this browser remembers the provider, public host, platform, chosen release, self-reported stage, failure code and last change (up to 14 days). No cloud keys, SSH keys, claim codes or project data are collected. Clear the record on a shared computer.",
      "仅此浏览器记住云商、公网 host、架构、所选发行、自报步骤、失败码与最后变更时间（最长 14 天）。不收集云密钥、SSH 私钥、认领码或项目数据；共用电脑请清除记录。")}</p>
    <noscript><p class="fine">${bi("Enable JavaScript to validate your host and the live release before generating a command. No unverified install command is printed. The preparation notes and official cloud guides remain readable.", "请启用 JavaScript，校验 host 与实时发行后再生成命令。不会输出未验证安装命令；准备说明和官方云指南仍可阅读。")}</p>
      <ul class="plain-list">${Object.values(cloudProviders).filter((provider) => provider.guide).map((provider) => `<li><a href="${provider.guide}" rel="noopener noreferrer">${bi(provider.en, provider.zh)}</a></li>`).join("")}</ul></noscript>
    ${available ? `<details class="download-integrity" data-server-files><summary>${bi("File details and checksums", "文件信息与校验值")}</summary><dl><div><dt><a href="${escapeHtml(catalog.manifest.url)}">release.json</a> · <a href="${escapeHtml(catalog.signature.url)}">release.json.sig</a></dt><dd><code>SHA-256 ${catalog.manifest.sha256}</code></dd></div>${platforms.map((platform) => `<div><dt><a href="${escapeHtml(catalog.runtime[platform].url)}">${platform}</a></dt><dd><code>SHA-256 ${catalog.runtime[platform].sha256}</code></dd></div>`).join("")}</dl></details>` : ""}
  </div>`;
}

export function wireServerInstall(document, { fetchCatalog = () => fetch("/server/catalog.json", {
  credentials: "omit", cache: "no-store", redirect: "error", headers: { accept: "application/json" },
}), clipboard = globalThis.navigator?.clipboard, storage, now = Date.now } = {}) {
  const root = document.querySelector("[data-server-install]");
  if (!root) return Promise.resolve();
  const find = (selector) => root.querySelector(selector);
  const all = (selector) => root.querySelectorAll(selector);
  const status = find("[data-server-status]");
  const form = find("[data-server-prepare]");
  const hostInput = find("[data-server-host]");
  const platformInput = find("[data-server-platform]");
  const preparedInput = find("[data-server-prepared]");
  const inputError = find("[data-server-input-error]");
  const retry = find("[data-server-retry]");
  let catalog = null;
  let journey = null;
  let copyValues = {};
  let local = storage;
  try {
    local ??= globalThis.localStorage;
    const raw = local?.getItem(journeyStorageKey);
    journey = readJourney(raw, now());
    if (raw && !journey) local.removeItem(journeyStorageKey);
  } catch { /* Storage can be disabled. */ }
  const savedNotice = (message) => { find("[data-server-progress]").innerHTML = message; };
  function persist() {
    try {
      if (journey) local?.setItem(journeyStorageKey, JSON.stringify(journey));
      else local?.removeItem(journeyStorageKey);
    } catch {
      savedNotice(bi("This browser cannot save progress. Keep the origin and use the recovery commands; your VM was not changed.",
        "此浏览器无法保存进度。请保留 origin 并使用恢复命令；云机器未被修改。"));
    }
  }
  function selected(selector) { return find(`${selector}:checked`)?.value; }
  function showPreparationPath() {
    const template = selected("[data-server-path]") === "template";
    form.hidden = template;
    find("[data-server-template]").hidden = !template;
    const provider = cloudProviders[selected("[data-server-provider]")];
    find("[data-server-guide]").innerHTML = provider?.guide
      ? `<a href="${provider.guide}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">${bi(`${provider.en}: official machine / networking guide`, `${provider.zh}：官方机器/网络准备指南`)}</a>`
      : bi("Use your provider's official Linux VM and firewall guide. OC does not configure its cloud API.", "请使用你的云商官方 Linux 机器和防火墙指南，OC 不调用其云 API。");
  }
  function setCode(name, value) {
    copyValues[name] = value;
    const code = find(`[data-server-code="${name}"]`);
    if (code) code.textContent = value;
    const block = find(`[data-server-block="${name}"]`);
    if (block) block.hidden = !value;
  }
  function updateRestore() {
    const field = find("[data-server-archive]");
    if (!field) return;
    let command = "";
    try { if (journey?.stage === "maintain") command = restoreCommand(field.value, find("[data-server-restore-confirm]").checked); } catch { /* Explicit confirmation and a valid path are required. */ }
    setCode("restore", command);
    find("[data-server-restore-status]").innerHTML = command ? bi("Generated only; review before running. The path and confirmation are not saved.",
      "仅已生成，执行前请检查。路径与破坏性确认不会保存。") : bi("Enter an absolute .zip path and confirm preservation/downtime to generate the command.",
      "输入绝对 .zip 路径并确认保全/停机，才会生成命令。");
    const button = find('[data-server-copy="restore"]');
    if (button) button.disabled = !command;
  }
  function render() {
    const stage = journey && find(`[data-server-stage="${journey.stage}"]`) ? journey.stage : "prepare";
    for (const section of all("[data-server-stage]")) section.hidden = section.dataset.serverStage !== stage;
    for (const item of all("[data-server-step]")) {
      const current = item.dataset.serverStep === stage;
      if (current) item.setAttribute("aria-current", "step"); else item.removeAttribute("aria-current");
    }
    find("[data-server-back]").hidden = stage === "prepare" || stage === "install" ||
      journey?.entry === "resume" && stage === "reach";
    find("[data-server-edit]").hidden = stage === "prepare";
    find("[data-server-generate]").disabled = !catalog;
    const files = find("[data-server-files]");
    if (files) files.hidden = !catalog;
    if (stage !== "maintain") {
      const confirmation = find("[data-server-restore-confirm]");
      if (confirmation) confirmation.checked = false;
    }
    copyValues = {};
    for (const code of all("[data-server-code]")) setCode(code.dataset.serverCode, "");
    if (journey) {
      const links = connectionLinks(journey.host);
      find("[data-server-origin]").textContent = links.origin;
      savedNotice(bi(`Your checklist, not a live check · ${escapeHtml(new Date(journey.updatedAt).toISOString())}. Confirmations do not prove installation, TLS, ownership or data recovery.`,
        `你的自查记录，非实时检测 · ${escapeHtml(new Date(journey.updatedAt).toISOString())}。勾选步骤不能证明安装、TLS、归属或数据恢复已成功。`));
      if (catalog && journey.entry === "install") setCode("install", buildServerInstallCommand(catalog, journey));
      setCode("diagnose", "sudo contextoctopus status && sudo contextoctopus doctor");
      setCode("health", reachabilityCommand(journey.host));
      setCode("claim", "sudo contextoctopus finish-setup");
      setCode("origin", links.origin);
      setCode("backup", "sudo contextoctopus backup");
      setCode("update", "sudo contextoctopus update && sudo contextoctopus status");
      setCode("address", `sudo contextoctopus address ${shellQuote(journey.host)} && sudo contextoctopus status`);
      setCode("uninstall", "sudo contextoctopus uninstall --confirm");
      for (const [selector, href] of [["[data-server-health]", links.health], ["[data-server-login]", links.login],
        ["[data-server-client]", links.client]]) {
        const link = find(selector);
        if (link) {
          link.setAttribute("href", href);
        }
      }
    } else {
      find("[data-server-origin]").textContent = "";
      savedNotice(bi("This is a guide, not remote monitoring. Progress is your own checklist; the site never probes your VM or verifies a claim for you.",
        "这是向导而非远程监控。进度是你的自查记录；本站不会探测机器或代你验证认领。"));
    }
    for (const button of all("[data-server-copy]")) button.disabled = !copyValues[button.dataset.serverCopy];
    for (const button of all("[data-server-next]")) button.disabled = button.dataset.serverNext === "install" && !catalog;
    find("[data-server-failure]").value = journey?.error || "";
    const failure = recovery[journey?.error];
    find("[data-server-recovery-text]").innerHTML = failure ? bi(failure[2], failure[3]) : "";
    if (failure) find("[data-server-recovery]").open = true;
    updateRestore();
    showPreparationPath();
  }
  function focusStage() {
    const section = find("[data-server-stage]:not([hidden])");
    const heading = section.querySelector("h4") || section;
    heading.tabIndex = -1;
    heading.focus();
  }
  if (journey) {
    hostInput.value = journey.host;
    platformInput.value = journey.platform;
    preparedInput.checked = true;
    find(`[data-server-provider][value="${journey.provider}"]`).checked = true;
  }
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const resume = event.submitter?.hasAttribute("data-server-resume") === true;
    if (!catalog && !resume) return;
    try {
      const plan = validateCloudPlan({ host: hostInput.value, platform: platformInput.value,
        provider: selected("[data-server-provider]"), path: selected("[data-server-path]"), prepared: preparedInput.checked });
      journey = createJourney(plan, resume ? null : catalog.release_id, now(), resume ? "resume" : "install");
      hostInput.value = plan.host;
      hostInput.setAttribute("aria-invalid", "false");
      inputError.textContent = "";
      render(); persist(); focusStage();
    } catch (error) {
      const hostError = error.message.startsWith("host_");
      hostInput.setAttribute("aria-invalid", hostError ? "true" : "false");
      inputError.innerHTML = hostError ? bi("Use a public IPv4 address or valid DNS name only, without scheme, port or path. Private, reserved, multicast and IPv6 addresses cannot use this path.",
        "请只填公网 IPv4 或合法 DNS 名，不含协议、端口、路径；私网、保留、组播及 IPv6 地址不支持此路径。") :
        bi("Choose a supported Linux CPU target and confirm the preparation checklist. Other systems cannot install this release.",
          "请选择受支持的 Linux CPU 目标，并确认准备条件；其他系统不可安装此发行。");
      (hostError ? hostInput : platformInput).focus();
    }
  });
  root.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-server-copy]");
    if (!button || !root.contains(button) || button.dataset.serverCopy === "install" && !catalog) return;
    const name = button.dataset.serverCopy;
    const value = copyValues[name];
    if (!value) return;
    try {
      await clipboard.writeText(value);
      status.innerHTML = bi("Copied only, not executed. Paste on the indicated machine and inspect the actual result.",
        "仅已复制，未执行。请在指定机器粘贴并核对实际结果。");
    } catch {
      status.innerHTML = bi("Clipboard unavailable. Select and copy the displayed block manually.", "剪贴板不可用，请选中显示的命令块手动复制。");
    }
  });
  for (const button of all("[data-server-next]")) button.addEventListener("click", () => {
    if (!journey || button.dataset.serverNext !== journey.stage || journey.stage === "install" && !catalog) return;
    journey = advanceJourney(journey, now()); render(); persist(); focusStage();
  });
  function edit() {
    hostInput.removeAttribute("aria-invalid");
    const archive = find("[data-server-archive]");
    if (archive) { archive.value = ""; find("[data-server-restore-confirm]").checked = false; }
    journey = null; inputError.textContent = ""; render(); persist(); focusStage();
  }
  find("[data-server-back]").addEventListener("click", () => {
    if (!journey) return;
    journey = { ...journey, stage: deploymentStages[deploymentStages.indexOf(journey.stage) - 1],
      error: null, updatedAt: now() };
    render(); persist(); focusStage();
  });
  find("[data-server-edit]").addEventListener("click", edit);
  find("[data-server-clear]").addEventListener("click", () => {
    form.reset();
    find('[data-server-path][value="existing"]').checked = true;
    find('[data-server-provider][value="tencent"]').checked = true;
    edit();
    savedNotice(bi("Browser progress cleared. This did not uninstall, unlink or erase anything on your machine.", "浏览器进度已清除；不会卸载、解绑或擦除机器上的任何内容。"));
  });
  for (const radio of all("[data-server-path], [data-server-provider]")) radio.addEventListener("change", showPreparationPath);
  find("[data-server-use-existing]").addEventListener("click", () => {
    find('[data-server-path][value="existing"]').checked = true; showPreparationPath();
  });
  find("[data-server-failure]").addEventListener("change", (event) => {
    const code = event.target.value;
    const failure = Object.hasOwn(recovery, code) ? recovery[code] : null;
    find("[data-server-recovery-text]").innerHTML = failure ? bi(failure[2], failure[3]) : "";
    if (journey) { journey = { ...journey, error: failure ? code : null, updatedAt: now() }; persist(); }
  });
  find("[data-server-archive]")?.addEventListener("input", updateRestore);
  find("[data-server-restore-confirm]")?.addEventListener("change", updateRestore);
  hostInput.addEventListener("input", () => {
    try { normalizePublicHost(hostInput.value); hostInput.setAttribute("aria-invalid", "false"); inputError.textContent = ""; }
    catch { hostInput.setAttribute("aria-invalid", "true"); }
  });
  async function refresh() {
    catalog = null; render(); retry.disabled = true;
    try {
      const response = await fetchCatalog();
      if (!response.ok || response.redirected || !response.headers.get("content-type")?.startsWith("application/json")) throw new Error("catalog_unavailable");
      const live = validateServerCatalog(await response.json());
      if (live.status !== "available" || serverCatalogBinding(live) !== root.dataset.serverCatalog) throw new Error("catalog_changed");
      catalog = live;
      if (journey?.stage === "install" && journey.release !== live.release_id) {
        journey = null;
        inputError.innerHTML = bi(recovery.catalog_changed[2], recovery.catalog_changed[3]);
        persist();
      }
      status.innerHTML = bi(`Version ${escapeHtml(live.version)} · approved official catalog confirmed. Your machine has not been checked.`,
        `版本 ${escapeHtml(live.version)} · 已确认获批官方目录，尚未检测你的机器。`);
    } catch {
      catalog = null;
      status.innerHTML = bi("The server version cannot be confirmed right now. No executable installer is offered. Reload this page, or recheck later; keep any existing instance and resume with its recovery commands.",
        "暂时无法确认服务器版本，不提供可执行安装器。请刷新页面或稍后重查；保留已有实例，用其恢复命令继续。");
    } finally { retry.disabled = false; render(); }
  }
  retry.addEventListener("click", () => { void refresh(); });
  return refresh();
}
