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
OC 的「Agent 与连接」里；登记之后才会显示它的种类和服务的项目。</p>
<p>机器可读合同在 <a href="{origin}/api/setup">{origin}/api/setup</a>，其中 connect 段给出同样的三步。
不要向用户索取密码或复制浏览器 Cookie。</p>
{optional_client}<h2 id="dispatch">领取任务</h2>
<p>只有当用户明确让你去 OC 领任务时才这样做：进入 {escape(contract["dispatch"]["role"])}，调用
{escape(contract["dispatch"]["tools"]["next"])}，按返回的任务说明执行。不要为 OC 创建定时任务、钩子或任何自我唤醒方式。</p>
<p>需要无人值守时，由用户另行安装 OC 自动驾驶；那是一个独立的产品，不属于接入。</p>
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
