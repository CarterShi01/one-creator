from dataclasses import dataclass
from html import escape
import json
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
        return DistributionPayload(self.launcher_renderer.render(base_url), "text/x-shellscript; charset=utf-8")

    def windows_launcher(self, base_url: str, agent: str = "mcp") -> DistributionPayload:
        return DistributionPayload(self.launcher_renderer.render_windows(base_url, agent), "text/plain; charset=utf-8")

    def setup_contract(self, base_url: str) -> dict:
        if self.releases is None:
            return self.launcher_renderer.setup_contract(base_url)
        return self.releases.setup_contract(base_url)

    def setup_guide(self, launcher_base_url: str) -> DistributionPayload:
        contract = self.setup_contract(launcher_base_url)
        origin = escape(contract["oc_origin"], quote=True)
        available = contract["software"]["state"] == "available"
        direct = contract["direct_mcp"]
        client_sections = "".join(
            f'<section><h3>{escape(client["label"])}</h3>'
            f'<pre><code>{escape(client["add_command"])}\n{escape(client["login_command"])}</code></pre>'
            f'<p>{escape(client["completion"])}</p></section>'
            for client in direct["clients"]
        )
        platform_sections = [
            f'<section><h3>{escape(platform["platform"])}</h3>'
            f'<p>{escape(" · ".join(platform["requirements"]))}</p>'
            f'<pre><code>{escape(platform["bootstrap_command"])}\n{escape(platform["enrollment_command"])}</code></pre>'
            '</section>'
            for platform in contract["platforms"]
        ]
        entry_rows = []
        for target in contract.get("entry_targets", []):
            notification = target["notification"]
            notification_label = (
                notification["mode"] if notification["state"] == "supported"
                else f'{notification["mode"]}（条件式）' if notification["state"] == "conditional"
                else "不支持"
            )
            entry_rows.append(
                f'<li><strong>{escape(target["label"])}</strong>：默认 '
                f'{escape(target["default_install_tier"])}；通知 {escape(notification_label)}</li>'
            )
        optional_client = (f"""<h2>可选：不支持 MCP OAuth 的 Agent</h2>
<p>只有当前 Agent 自己不能完成 MCP OAuth 时才需要这一节。它安装一个可选的 OC 命令行入口，由它代为登记 MCP。
替换 enroll 的 --agent 值：claude、codex、pi、copilot 或 mcp。</p>
{"".join(platform_sections)}
<p>首轮等待浏览器设备授权时，在用户核对机器和范围后，把一次性验证码交回发起的 Agent；
使用同一 enroll 命令追加 --code 验证码继续。验证码不是密码，只能使用一次。</p>
<p>Windows 使用 $HOME\\.oc\\bin\\oc.cmd 入口；Claude 兼容 /oc.ps1?agent=claude，
Codex 兼容 /oc-codex.ps1，通用宿主兼容 /oc-mcp.ps1。</p>
""" if available else "")
        body = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>把 Agent 接入 OC</title></head>
<body><main><h1>把 Agent 接入 OC：一个 MCP 地址，一次浏览器同意</h1>
<p>接入只需要两样东西：MCP 地址 <code>{escape(direct["endpoint"])}</code>（streamable-http），
以及用户在浏览器里同意一次（OAuth 授权码 + PKCE）。不需要 OC 客户端、不需要本机 OC、
不需要任何反向控制通道，也不复制任何 token。</p>
<h2>1. 添加 MCP 地址并登录</h2>
{client_sections}
<section><h3>其他支持 MCP 的 Agent</h3><p>{escape(direct["generic"])}</p></section>
<h2>2. 登记自己</h2>
<p>连接成功后调用一次 {escape(direct["after_connect"]["tool"])}。用户同意的那一刻，这个 Agent 就会出现在
OC 的「Agent 与连接」里；登记之后才会显示它的种类、唤醒方式和服务的项目。</p>
<p>机器可读合同在 <a href="{origin}/api/setup">{origin}/api/setup</a>，其中 connect 段给出同样的三步。
不要向用户索取密码或复制浏览器 Cookie。</p>
{optional_client}<h2>外部桌面 Agent 按能力分档</h2>
<p>connected 只连接 MCP；notified 还可收到 OC 的 Message 提醒。两档都不受 OC 控制。
目标在 entry_targets 中时，先按其 MCP 模板连接；仅在通知为 supported 且用户另行同意
OC → Provider 权限后配置通知 Adapter。conditional 默认停在 connected。</p>
<ul>{"".join(entry_rows)}</ul>
<h2 id="dispatch">接入之后：让 OC 能把工作交给这个 Agent</h2>
<p>读取机器可读合同的 dispatch 段。Agent 自己选择它支持的最强唤醒方式并自行设置；
建立定时任务或安装 hook 之前先征得用户同意。然后调用 {escape(contract["dispatch"]["tools"]["register"])}，
再让一个新会话调用一次 {escape(contract["dispatch"]["tools"]["next"])}。</p>
<p>Agent 自己的定时任务属于 Agent。OC 只记录它们，不运行、不触发。</p>
</main></body></html>"""
        return DistributionPayload(body.encode(), "text/html; charset=utf-8")

    def setup_redirect(self, verification_url: str) -> DistributionPayload:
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

    def manifest(self, target: str, channel: str, actor: DistributionActor) -> DistributionPayload:
        require_read(actor)
        return DistributionPayload(self.releases.manifest(target, channel), "application/json")

    def artifact(self, digest: str, actor: DistributionActor) -> DistributionPayload:
        require_read(actor)
        return DistributionPayload(self.releases.artifact(digest), "application/gzip")

    def bundle(self, target: str, manifest: bool, actor: DistributionActor) -> DistributionPayload:
        require_read(actor)
        return DistributionPayload(self.releases.bundle(target, manifest), "application/json" if manifest else "application/gzip")

    def append_receipt(self, command: dict, actor: DistributionActor) -> dict:
        return self.audit.append(normalize_receipt(command, actor))


__all__ = ["DistributionApplication"]
