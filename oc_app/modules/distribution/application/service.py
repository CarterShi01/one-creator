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

    def setup_contract(self, base_url: str, runtime_url: str) -> dict:
        if self.releases is None:
            return self.launcher_renderer.setup_contract(base_url, runtime_url)
        return self.releases.setup_contract(base_url, runtime_url)

    def setup_guide(self, launcher_base_url: str, runtime_url: str) -> DistributionPayload:
        contract = self.setup_contract(launcher_base_url, runtime_url)
        origin = escape(contract["oc_origin"], quote=True)
        platform_sections = []
        available = contract["software"]["state"] == "available"
        for platform in contract["platforms"]:
            command = (platform["bootstrap_command"] or "") + "\n" + (platform["enrollment_command"] or "")
            platform_sections.append(
                f'<section><h2>{escape(platform["platform"])}</h2>'
                f'<p>{escape(" · ".join(platform["requirements"]))}</p>'
                + (f'<pre><code>{escape(command)}</code></pre>' if available else '<p>接入软件尚未发布，不能假装安装已完成。</p>')
                + '</section>'
            )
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
                f'{escape(target["default_install_tier"])}；通知 {escape(notification_label)}；'
                f'Session 管控 {escape(target["management"]["state"])}</li>'
            )
        reason = contract["software"].get("reason")
        body = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Agent 主动接入 OC</title></head>
<body><main><h1>由当前 Agent 按指引主动接入 OC</h1>
<p>用户只需下载 OC，启动自己的 OC 或连接已有 OC，再把本页交给目标机器已有的 Agent。
OC 桌面不扫描、安装或修改 Agent；执行机器不必另装 OC 桌面窗口。</p>
<p>Agent 先读取 <a href="{origin}/api/setup">机器可读接入合同</a>，核对当前 OC、软件可用性、平台与授权范围。
不要从网页中猜测可执行命令，不要向用户索取密码或复制浏览器 Cookie。</p>
<p>{escape(reason or "接入软件已验证。先取得用户授权，再执行平台入口。")}</p>
{"".join(platform_sections)}
<h2>选择当前 Agent，再明确授权</h2>
<p>替换 enroll 的 --agent 值：claude、codex、pi、copilot 或 mcp。
仅接入工具时使用 --mcp-only；确认允许后台执行后，在同一次流程使用 --managed --confirmed。
默认 MCP 入口不会偷偷启用 Host。</p>
<pre><code>oc enroll --agent claude --managed --confirmed
oc enroll --agent codex --managed --confirmed
oc enroll --agent pi --managed --confirmed
oc enroll --agent copilot --managed --confirmed
oc enroll --agent mcp --mcp-only</code></pre>
<p>首轮等待浏览器设备授权时，在用户核对机器和范围后，把一次性验证码交回发起的 Agent；
使用同一 enroll 命令追加 --code 验证码继续。不需要逐 Session 重新接入。</p>
<h2>外部桌面 Agent 按能力分档</h2>
<p>connected 只连接 MCP；notified 可收到 OC 的 Message 提醒但不受控；managed 才能管理声明的
Session。目标在 entry_targets 中时，先按其 MCP 模板连接；仅在通知为 supported 且用户另行同意
OC → Provider 权限后配置通知 Adapter。conditional 默认停在 connected。</p>
<ul>{"".join(entry_rows)}</ul>
<p>Windows 使用 $HOME\\.oc\\bin\\oc.cmd 入口；Claude 兼容 /oc.ps1?agent=claude，
Codex 兼容 /oc-codex.ps1，通用宿主兼容 /oc-mcp.ps1。
Codex 的 config.toml 与通用宿主的 mcp-registration.json 只按已认领配置更新，不把 token 放进原生配置。</p>
<h2 id="resident">已接入机器追加受管执行</h2>
<p>仍使用同一 enroll --agent NAME --managed --confirmed 命令。它读取已认证 Client 的
--machine 身份与 Provider 地址，不从网页或用户自由输入推断运行服务。
重复执行复用已有 Host，不重启现场、不扩大目录权限、不启用 Project 自动化。</p>
<p>Provider 地址：{escape(contract["provider"]["server_url"] or "尚未配置，受管执行不可用")}。
此公开信息不授予 Provider 登录权限。</p>
<p>受管新工作使用声明支持的 oc agent 入口或 OC 工作入口。原生裸 CLI/IDE 的新会话捕获未支持时必须报告，
不能以 MCP 连通、历史导入或 Host 在线冒充所有 Session 已纳管。</p>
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
