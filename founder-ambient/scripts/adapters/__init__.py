"""founder-ambient 采集 adapter —— 每个 adapter 薄薄包一个开源采集件(glue-only)。

约定:每个 adapter 暴露 `collect(source: dict) -> dict`,返回原始 snapshot(写 snapshots/),
缺账号/数据/采集件时 raise NotConfigured(refresh.py 捕获后 skip,结构在但不跑通=预期)。
provider 名 → adapter 的映射在 REGISTRY。
"""
from .beancount import BeancountAdapter
from .github import GithubAdapter
from .activitywatch import ActivityWatchAdapter
from .hpi import HPIAdapter

REGISTRY = {
    "beancount": BeancountAdapter,
    "github": GithubAdapter,
    "activitywatch": ActivityWatchAdapter,
    "host-probe": None,   # 主机探针:薄 shell,refresh.py 内联(无外部采集件)
    "hpi": HPIAdapter,
}
