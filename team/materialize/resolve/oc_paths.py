#!/usr/bin/env python3
"""OC 母项目专属状态的规范位置 —— 单一真相源,杜绝路径漂移。

one-creator 是「母项目」:它的元工作状态(学习回流候选 .oc-candidates.json、
团队整队形建议 .oc-suggestions.json 等)属于**项目层**,该落在 Hermes 原生的
per-project home `$HERMES_HOME/projects/one-creator/`,而**不是全局根** `$HERMES_HOME/`
(全局根只放 Hermes 原生、跨所有项目通用的状态:USER/MEMORY/sessions/config…)。
这对齐 CLAUDE.md 的「全局层 vs 项目层,冲突项目层优先」——这些本就是项目层、曾被错放进全局层。

凡读写这些 OC 台账的代码(reflux-reflect / promote-learned / gen-portal / 整队形 workflow)
都经此模块,**任何一方自拼路径 = 漂移**(= .oc-suggestions.json 曾被写错层那种 bug 的根因)。
"""
import glob
import os

OC_PROJECT_SLUG = "one-creator"


def resolve_hermes_home(team_dir=None):
    """统一解析 $HERMES_HOME:OC_HERMES_HOME → HERMES_HOME → glob /home/*/.hermes → fallback。
    team_dir 传 team/ 目录时,最后兜底到其同级的 hermes-home。"""
    for h in (os.environ.get("OC_HERMES_HOME"), os.environ.get("HERMES_HOME")):
        if h and os.path.isdir(h):
            return h
    cands = [c for c in sorted(glob.glob("/home/*/.hermes")) if os.path.isdir(os.path.join(c, "projects"))]
    if cands:
        return cands[0]
    if team_dir:
        return os.path.join(os.path.dirname(team_dir), "hermes-home")
    return os.path.expanduser("~/.hermes")


def oc_project_home(hermes_home):
    """OC 母项目 home = $HERMES_HOME/projects/one-creator/(Hermes 原生 per-project home)。"""
    return os.path.join(hermes_home, "projects", OC_PROJECT_SLUG)


def oc_ledger(hermes_home, name, ensure_dir=False):
    """OC 专属台账规范路径,如 oc_ledger(h, '.oc-candidates.json')。
    写方传 ensure_dir=True 自动建 projects/one-creator/(读方不必)。"""
    home = oc_project_home(hermes_home)
    if ensure_dir:
        os.makedirs(home, exist_ok=True)
    return os.path.join(home, name)
