"""compile/_shared/runner_bootstrap.py — 把 `oc run` 铺进 `~/.oc/runner/`(ADR 0094 / brief §7)。

hand-neutral 内核(与 `squad_policy.py` 同一层次,ADR 0050):cc/apply.sh 与 codex/apply.sh
都调这一份,不各写一遍。**无条件铺文件、`enabled: false` 只在配置不存在时才写**——
装是无条件的,开不是(ADR 0094 两道合取的第一道)。不加勾选框、不加提示、不多问一步。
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
    """team_dir = TEAM_DIR(fast-path 是真 repo 的 team/,bundle 路是解包出来的 team/ 副本;
    两条路对这个函数完全一样——它只认相对路径,不关心自己身处 repo 还是 tmp 解包目录)。"""
    src = os.path.join(team_dir, "materialize", "client", "runner")
    if not os.path.isdir(src):
        return None  # bundle 未收进 client/runner(旧版本 bundle / 单元测试的最小 TEAM_DIR)—— 静默跳过,不报错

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
