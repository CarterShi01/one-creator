#!/usr/bin/env python3
"""oc_project.py — 「这是不是一个 OC 项目」+「slug 是什么」的唯一判据(锚驱动)。

手侧 hook / 门(oc-gate、squad_gate…)共用这一份(DRY:一个判据)。设计:docs/design/onboarding.md §3。

**opt-in 真相 = 锚存在**(或 OC_PROJECT env 显式):
  - 有 `.oc/project` 锚,或 `OC_PROJECT` 非空 → 是 OC 项目;slug 取之。
  - 都没有 → **不是** OC 项目(slug=""),门一律硬静默 / deny。

**绝不回落 git-remote / basename。** 那是 ADR 0004 脑侧 registry 的 slug 解析(`brain-mcp/project.py`),
不是手侧 opt-in 判据。在门里回落会让"没接入的目录"凭目录名/仓名撞上已接入 slug → 误激活 hook、
漏别人的 squad(docs/design/onboarding.md §6 软隔离漏洞)。手侧判据只认显式锚 / 显式 env。
"""
import os

# 唯一锚 = `.oc/project`(目录形式,内容一行 slug)。旧扁平 `.oc-project` 已全仓退役,不再读。
_ANCHOR = os.path.join(".oc", "project")


def _read_anchor(d):
    """读锚:首个非空、非注释行 = slug。读不到返回 ""。"""
    try:
        with open(os.path.join(d, _ANCHOR), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    return line
    except OSError:
        pass
    return ""


def oc_slug(cwd=None):
    """OC 项目 slug:OC_PROJECT env > 锚内容 > ""(空 = 非 OC 项目)。无 git-remote / basename 回落。"""
    env = os.environ.get("OC_PROJECT", "").strip()
    if env:
        return env
    d = (cwd or os.getcwd()).rstrip("/") or "/"
    return _read_anchor(d)


def is_oc_project(cwd=None):
    """是不是 OC 项目 = 有锚 或 OC_PROJECT env 显式(= oc_slug 非空)。"""
    return bool(oc_slug(cwd))
