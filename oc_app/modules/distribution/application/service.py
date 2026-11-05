from dataclasses import dataclass
from html import escape
import json
import shlex
from urllib.parse import urlsplit, urlunsplit

from ..api import DistributionActor, DistributionPayload
from ..domain import normalize_receipt, require_read
from .ports import AuditSink, LauncherRenderer, ReleaseCatalog


def _public_url(value: str) -> str:
    parsed = urlsplit(str(value or "").rstrip("/"))
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("public URL must be absolute HTTP(S)")
    if parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment:
        raise ValueError("public URL must not contain credentials, query or fragment")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", ""))


@dataclass(slots=True)
class DistributionApplication:
    releases: ReleaseCatalog
    launcher_renderer: LauncherRenderer
    audit: AuditSink

    def launcher(self, base_url: str) -> DistributionPayload:
        return DistributionPayload(self.launcher_renderer.render(base_url),
                                   "text/x-shellscript; charset=utf-8")

    def windows_launcher(self, base_url: str, agent: str = "mcp") -> DistributionPayload:
        return DistributionPayload(self.launcher_renderer.render_windows(base_url, agent),
                                   "text/plain; charset=utf-8")

    def setup_guide(self, launcher_base_url: str, runtime_url: str) -> DistributionPayload:
        """Render the stable Agent-readable entry without giving Cockpit CLI truth."""
        public_base = _public_url(launcher_base_url)
        launcher = escape(shlex.quote(public_base + "/oc"), quote=True)
        windows_launcher = escape("'" + (public_base + "/oc.ps1?agent=claude").replace("'", "''") + "'", quote=True)
        windows_codex_launcher = escape("'" + (public_base + "/oc-codex.ps1").replace("'", "''") + "'", quote=True)
        windows_mcp_launcher = escape("'" + (public_base + "/oc-mcp.ps1").replace("'", "''") + "'", quote=True)
        runtime = escape(shlex.quote(_public_url(runtime_url)), quote=True)
        runtime_command = (
            f"curl -fsSL {launcher} | bash -s -- --agent pi --runtime {runtime}"
        )
        claude_command = f"curl -fsSL {launcher} | bash -s -- --agent claude"
        codex_command = f"curl -fsSL {launcher} | bash -s -- --agent codex"
        mcp_command = f"curl -fsSL {launcher} | bash -s -- --agent mcp --defer-hand-adapter"
        body = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>接入 OC</title><script src="/setup-redirect.js" defer></script></head>
<body><main><h1>把当前 Agent 和这台机器接入 OC</h1>
<p>这是给已经安装并登录原生 Agent 的开发机使用的稳定入口。用户只使用 OC；运行组件由 OC 在内部管理。</p>
<p>请先识别操作系统和当前 Agent，再自行完成安装。不要让用户复制或解释下面的命令：</p>
<h2>Claude Code（包括 VS Code 扩展）</h2>
<p>Windows 使用机器中已有的 WSL：</p>
<pre><code>irm {windows_launcher} | iex</code></pre>
<p>macOS、Linux 或已经位于 WSL 的 Claude 使用：</p>
<pre><code>{claude_command}</code></pre>
<p>两条路径进入同一个 OC Client、设备授权、Hand 凭据和 MCP 桥流程。Windows 只增加宿主 adapter，把 <code>wsl.exe → oc mcp proxy</code> 合并到 Windows 用户的 Claude MCP 配置。用户批准并把验证码发回当前对话后，Windows 执行 <code>$HOME\\.oc\\bin\\oc.cmd join 验证码</code>，其他平台执行 <code>oc join 验证码</code>。完成后新建 Claude 对话，让 MCP 注册生效。不要询问用户的 OC 密码。</p>
<h2>Codex 桌面应用、CLI 或 IDE</h2>
<p>Windows 使用机器中已有的 WSL：</p>
<pre><code>irm {windows_codex_launcher} | iex</code></pre>
<p>macOS、Linux 或已经位于 WSL 的 Codex 使用：</p>
<pre><code>{codex_command}</code></pre>
<p>两条路径安装同一个 OC Client。Windows adapter 把 <code>wsl.exe → oc mcp proxy</code> 合并到 <code>%USERPROFILE%\\.codex\\config.toml</code>；其他平台合并用户级 <code>~/.codex/config.toml</code>。用户批准并把验证码发回当前对话后，Windows 执行 <code>$HOME\\.oc\\bin\\oc.cmd join 验证码</code>，其他平台执行 <code>oc join 验证码</code>，再新建 Codex 对话。</p>
<h2>其他支持 stdio MCP 的 Agent</h2>
<p>Windows 使用机器中已有的 WSL：</p>
<pre><code>irm {windows_mcp_launcher} | iex</code></pre>
<p>macOS、Linux 或已经位于 WSL 的 Agent 使用：</p>
<pre><code>{mcp_command}</code></pre>
<p>这条路径仍使用同一个设备授权、OC Client、作用域凭据和 <code>oc mcp proxy</code>。Windows 会生成 <code>%USERPROFILE%\\.oc\\mcp-registration.json</code>，其他平台会生成 <code>~/.oc/client/mcp-registration.json</code>。当前 Agent 只需把这份标准 MCP 声明转换为自身的配置位置和格式。</p>
<h2>Pi 或同时接入运行能力</h2>
<pre><code>{runtime_command}</code></pre>
<p>Session 与运行能力沿用同一个 Client，是否启用由用户后续需求和本机 Agent readiness 决定。</p>
<h2 id="resident">给已接入的机器启用常驻执行</h2>
<p>当用户要让某台<strong>已经接入</strong>的机器具备常驻执行能力时，执行这一节。接入本身只给出 Session 与能力；常驻执行才让 OC 能在那台机器上建立 Session 并自动执行已验收的 Task。首次接入时没有带上运行能力，并不需要重新接入。</p>
<p>先把下面四项全部检查完，一次把缺的项一起报给用户，不要边装边报：</p>
<ol>
<li>当前这台机器就是用户所指的那台：核对 <code>~/.oc/client/machine-ref</code> 与用户给出的 Machine 是否一致；不一致就停下来问。</li>
<li>Node.js 22 或更高，并且在随后执行安装的那个 shell 里它就是被选中的版本——常驻服务会把当时的 PATH 固化进服务定义。</li>
<li>这台机器上有一个已安装<strong>并已登录</strong>的 Agent（Pi、Codex 或 Claude Code）。Windows 上必须是 WSL 里的那一份，因为 OC Client 与常驻服务都在 WSL 内运行。</li>
<li>有一个能在无人登录时存活的用户级服务管理器：Linux 与 WSL 用 systemd user，macOS 用 launchd。Linux 与 WSL 还需要 <code>loginctl enable-linger &lt;用户&gt;</code>，否则最后一个会话退出时常驻服务会一起停。WSL 另需 <code>/etc/wsl.conf</code> 里的 <code>systemd=true</code>；Windows 重启后 WSL 要至少被启动一次，常驻才会回来。</li>
</ol>
<p>四项齐备并得到用户确认后执行。<code>--machine</code> 不可省略，否则启用出来的运行现场无法归属到这台机器，在 Cockpit 中不可见：</p>
<pre><code>"$HOME/.local/bin/oc" connect --server {runtime} --machine '&lt;用户给出的 Machine&gt;'</code></pre>
<p>过程中会要求在浏览器用同一个 OC 账号登录一次。不要询问用户的 OC 密码。完成后用 <code>"$HOME/.local/bin/oc" omnigent status</code> 回读，并告诉用户在 Cockpit 的“机器与 Agent”里确认那台机器的常驻执行已变为“已启用”。</p>
</main></body></html>\n"""
        return DistributionPayload(body.encode(), "text/html; charset=utf-8")

    def setup_redirect(self, verification_url: str) -> DistributionPayload:
        """Send a human reader to Cockpit's setup instructions."""
        target = _public_url(verification_url)
        if target.endswith("/link"):
            target = target.removesuffix("/link")
        elif target.endswith("/setup"):
            target = target.removesuffix("/setup")
        encoded = json.dumps(target, ensure_ascii=True)
        body = f"""(() => {{
  const target = new URL("/setup", {encoded});
  window.location.replace(target);
}})();\n"""
        return DistributionPayload(body.encode(), "application/javascript; charset=utf-8")

    def manifest(self, target: str, channel: str,
                 actor: DistributionActor) -> DistributionPayload:
        require_read(actor)
        return DistributionPayload(self.releases.manifest(target, channel), "application/json")

    def artifact(self, digest: str, actor: DistributionActor) -> DistributionPayload:
        require_read(actor)
        return DistributionPayload(self.releases.artifact(digest), "application/gzip")

    def bundle(self, target: str, manifest: bool,
               actor: DistributionActor) -> DistributionPayload:
        require_read(actor)
        return DistributionPayload(self.releases.bundle(target, manifest),
                                   "application/json" if manifest else "application/gzip")

    def append_receipt(self, command: dict, actor: DistributionActor) -> dict:
        return self.audit.append(normalize_receipt(command, actor))


__all__ = ["DistributionApplication"]
