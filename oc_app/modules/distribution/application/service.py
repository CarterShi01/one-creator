from dataclasses import dataclass
from html import escape
import json
from urllib.parse import urlsplit, urlunsplit

from ..api import DistributionActor, DistributionPayload
from ..domain import require_read
from .ports import LauncherRenderer, ReleaseCatalog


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
        direct = contract["direct_mcp"]
        client_sections = "".join(
            f'<section><h3>{escape(client["label"])}</h3>'
            f'<pre><code>{escape(chr(10).join(client["lines"]))}</code></pre>'
            f'<p>{escape(client["then"])}</p></section>'
            for client in direct["clients"]
        )
        body = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>把 Agent 接入 OC</title></head>
<body><main><h1>把 Agent 接入 OC：一个 MCP 地址，一次浏览器同意</h1>
<p>接入只需要两样东西：MCP 地址 <code>{escape(direct["endpoint"])}</code>（streamable-http），
以及用户在浏览器里同意一次（OAuth 授权码 + PKCE）。不需要 OC 客户端、不需要本机 OC、
不需要任何反向控制通道，也不复制任何 token。</p>
<h2>1. 添加 MCP 地址并登录</h2>
{client_sections}
<section><h3>其他支持 MCP 的 Agent</h3><p>把这句话发给它：</p><blockquote>{escape(direct["instruction"])}</blockquote>
<p>{escape(direct["generic"])}</p></section>
<h2>2. 登记自己</h2>
<p>连接成功后调用一次 {escape(direct["after_connect"]["tool"])}。用户同意的那一刻，这个 Agent 就会出现在
OC 的「Agent」页里；登记之后才会显示它的种类和服务的项目。</p>
<p>机器可读合同在 <a href="{origin}/api/setup">{origin}/api/setup</a>，其中 connect 段给出同样的三步。
不要向用户索取密码或复制浏览器 Cookie。</p>
<h2 id="dispatch">领取任务</h2>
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


__all__ = ["DistributionApplication"]
