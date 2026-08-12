"""Deploy `oc run` into `~/.oc/runner/`.

A hand-neutral kernel: both adapters call this one implementation rather than
each writing it. Files are deployed unconditionally; `enabled: false` is written
only when no configuration exists yet — installing is unconditional, enabling is
not. No checkbox, no prompt, no extra step.
"""
import os
import shutil

_DEFAULT_CONFIG = """\
enabled: false            # ★ 默认 false。这一项归**这台机器的主人**
projects: []              # 空 = 不领任何项目;显式列 slug 才领
engine: hermes            # 本轮 runner 只跑 Hermes;CC/Codex 等 ACP 化后再作为 driver 插件接入
driver: hermes-acp         # ACP-first 标准路径;cli 仅 legacy/debug,不作为 L3 默认
poll:
  idle_seconds: 30        # 空队列时的基础间隔
  max_backoff_seconds: 300
concurrency: 1             # 同时最多几张卡。>1 时每张卡仍是独立进程
limits:
  weekly_session_minutes: 600   # 额度闸;超了自停 + 上浮到收件箱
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
"""


def deploy(team_dir):
    """team_dir is TEAM_DIR: the real repo's team/ on the fast path, or an unpacked copy
    on the bundle path. Both look identical to this function, which only reads
    relative paths and does not care which one it is in."""
    src = os.path.join(team_dir, "materialize", "client", "runner")
    if not os.path.isdir(src):
        return None  # a bundle without client/runner (older bundle, or a minimal test
        # TEAM_DIR) silently skips rather than erroring

    oc_home = os.path.expanduser(os.environ.get("OC_HOME") or "~/.oc")
    dst = os.path.join(oc_home, "runner")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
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
