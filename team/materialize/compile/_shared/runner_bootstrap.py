"""compile/_shared/runner_bootstrap.py — 把顶层 Runner 制品铺进 `~/.oc/runner/`。

hand-neutral 内核(与 `squad_policy.py` 同一层次,ADR 0050):cc/apply.sh 与 codex/apply.sh
都调这一份,不各写一遍。**无条件铺文件、`enabled: false` 只在配置不存在时才写**——
装是无条件的,开不是(ADR 0094 两道合取的第一道)。不加勾选框、不加提示、不多问一步。

源码authority在仓库顶层 ``runner/``。本模块只负责运输/安装，不import Runner实现。
repo fast-path 从 ``<repo>/runner`` 取；bundle 路由 ``OC_RUNNER_SOURCE`` 指向解包制品；
旧bundle仍可从历史 ``team/materialize/client/runner`` 读取，便于滚动升级。
"""
import os
import shutil

_DEFAULT_CONFIG = """\
version: 2
enabled: false            # ★ 安装不等于授权；默认绝不领卡
runner_id: ""             # 空则按 hostname:OC_HAND 派生；常驻节点建议显式写稳定值
hand_ref: ""              # execution_policy.allowed_hand_refs 使用的可选 hand:// ref
projects: {}              # slug: {workdir: /safe/clone, concurrency: 1}
engine: hermes
driver: hermes-acp
mode: execute
max_cards_per_poll: 1
poll:
  idle_seconds: 30        # 空队列时的基础间隔
  max_backoff_seconds: 300
  wake_seconds: 5         # idle heartbeat；读取 /do best-effort kick 水位
workers:
  global: 2
  per_project: 1
  lease_renew_seconds: 300
  cancel_check_seconds: 10
  shutdown_grace_seconds: 30
workspace:
  isolation: worktree
  root: ~/.oc/workspaces
  allow_dirty_source: false
  allow_shared: false
limits:
  weekly_session_minutes: 600   # 额度闸;超了在领卡前停止该 lane
  max_pending_human: 10         # 待人项背压；达到后不再领新自动卡
runlog:
  dir: ~/.oc/runlogs
  keep_days: 30
  push: false              # 默认不回传(数据驻留,ADR 0091 §6.3);按需用 oc run logs --push
gateway:
  url: ""                  # Hermes Gateway /v1;也可用 OC_HERMES_GATEWAY_URL
  key: ""                  # 也可用 OC_HERMES_GATEWAY_KEY/API_SERVER_KEY
  workspace: ""
  model: ""
  provider: ""
  toolsets: []
  observe_seconds: 2
  max_run_seconds: 3600
drivers:
  claude-code-acp:
    enabled: false
    transport: gateway-v1
    gateway: {url: ""}
  codex-acp:
    enabled: false
    transport: gateway-v1
    gateway: {url: ""}
  claude-code-print:
    enabled: false
    transport: process-json-v1
    binary: claude
    permission_mode: dontAsk
    allowed_tools: []
    use_assignee_agent: false
    allow_api_key: false
  codex-exec:
    enabled: false
    transport: process-json-v1
    binary: codex
    sandbox: workspace-write
    profile: ""             # 可选 $CODEX_HOME/<name>.config.toml；只作用于本 Runner lane
    approve_for_me: false
    allow_api_key: false
"""


def _source(team_dir):
    explicit = os.environ.get("OC_RUNNER_SOURCE")
    candidates = [
        explicit,
        os.path.join(os.path.dirname(os.path.abspath(team_dir)), "runner"),
        os.path.join(team_dir, "materialize", "client", "runner"),  # legacy bundle
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(os.path.join(candidate, "oc_runner.py")):
            return os.path.abspath(candidate)
    return None


def deploy(team_dir):
    """team_dir = TEAM_DIR(fast-path 是真 repo 的 team/,bundle 路是解包出来的 team/ 副本;
    两条路对这个函数完全一样——它只认相对路径,不关心自己身处 repo 还是 tmp 解包目录)。"""
    src = _source(team_dir)
    if not src:
        return None  # 旧/最小 bundle 未带 Runner——保持历史的静默跳过兼容

    oc_home = os.path.expanduser(os.environ.get("OC_HOME") or "~/.oc")
    dst = os.path.join(oc_home, "runner")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for root, _dirs, files in os.walk(dst):
        for fn in files:
            if fn.endswith(".py") or fn.endswith(".ps1"):
                os.chmod(os.path.join(root, fn), 0o755)

    config_path = os.path.join(oc_home, "runner.yaml")
    wrote_config = False
    if not os.path.isfile(config_path):
        os.makedirs(oc_home, exist_ok=True)
        with open(config_path, "w", encoding="utf-8") as f:
            f.write(_DEFAULT_CONFIG)
        wrote_config = True
    return {"dst": dst, "config_path": config_path, "wrote_config": wrote_config}
