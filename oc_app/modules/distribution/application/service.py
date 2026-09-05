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

    def setup_guide(self, launcher_base_url: str, runtime_url: str) -> DistributionPayload:
        """Render the stable Agent-readable entry without giving Cockpit CLI truth."""
        launcher = escape(shlex.quote(_public_url(launcher_base_url) + "/oc"), quote=True)
        runtime = escape(shlex.quote(_public_url(runtime_url)), quote=True)
        command = (
            f"curl -fsSL {launcher} | bash -s -- --agent pi --runtime {runtime}"
        )
        body = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>接入 OC</title><script src="/setup-redirect.js" defer></script></head>
<body><main><h1>把当前 Agent 和这台机器接入 OC</h1>
<p>这是给已经安装并登录原生 Agent 的开发机使用的稳定入口。用户只使用 OC；运行组件由 OC 在内部管理。</p>
<p>请让当前 Agent 识别自己的类型，然后执行对应命令：</p>
<pre><code>{command}</code></pre>
<p>如果当前是 Codex 或 Claude，把 <code>pi</code> 换成 <code>codex</code> 或 <code>claude</code>。命令会显示浏览器授权链接；只在浏览器登录 OC 并确认，不要在 Agent 对话里输入密码或 token。</p>
<p>OC 不扫描或接管当前裸对话。安装完成后，按命令提示从同一项目目录重新打开受 OC 管理的 Agent。</p>
</main></body></html>\n"""
        return DistributionPayload(body.encode(), "text/html; charset=utf-8")

    def setup_redirect(self, verification_url: str) -> DistributionPayload:
        """Send browsers to Cockpit's approval surface, preserving only the short code."""
        target = _public_url(verification_url).removesuffix("/setup")
        encoded = json.dumps(target, ensure_ascii=True)
        body = f"""(() => {{
  const input = new URL(window.location.href);
  const target = new URL("/", {encoded});
  target.searchParams.set("setup", "1");
  const code = input.searchParams.get("code");
  if (code) target.searchParams.set("code", code);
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
