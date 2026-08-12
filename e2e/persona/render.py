#!/usr/bin/env python3
"""persona 渲染器 —— 一份声明,两个视图。

    render.py <id> actor    → 注入 actor 的 system 追加段(演什么)
    render.py <id> judge    → 注入 judge 的评分标尺(按什么打分)
    render.py <id> kinds    → 三桶反馈的归类判据(JSON,给 judge 的 schema 用)

**为什么要有这个文件**:actor 与 judge 如果各自解析同一份 yaml、各写一遍措辞,
半年后两边就会漂(演的是 A、按 B 打分,而没有任何报错)。渲染收在一处 = 结构性对齐。

纯 stdlib 之外只用 pyyaml(仓内 team/ 已依赖它,不新增依赖面)。
"""
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))


def load(persona_id):
    path = os.path.join(HERE, f"{persona_id}.yaml")
    if not os.path.isfile(path):
        raise SystemExit(f"persona 不存在:{path}")
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _bullets(items):
    return "\n".join(f"- {x}" for x in (items or []))


def as_actor(p):
    """给 actor 的 system 追加段。

    ⚠️ 只讲**他是谁**,不讲**他该怎么做** —— 后者是被测项(可发现性)。
    `does_not_know` 必须显式说出来,否则模型会用自己的先验把缺口补上,测出来的是模型的
    知识面而不是系统的可用性。
    """
    sf = p.get("starts_from") or {}
    start_block = ""
    if sf:
        start_block = (
            f"\n你的**全部**起点信息只有这些,没有别的:\n"
            f"- 你是从 {sf.get('surface')} 开始的\n"
            f"- 然后:{sf.get('then')}\n"
            "别假装你还知道其它入口或用法 —— 你不知道。\n"
        )
    return f"""你现在扮演一个真实用户,不是助手。你的身份:{p['title']}。
{start_block}
你会的:
{_bullets(p.get('knows'))}

你**不知道**的(重要:即使你其实知道,也要按不知道来演,否则测不出系统好不好用):
{_bullets(p.get('does_not_know'))}

你不会做的事:
{_bullets(p.get('never'))}

遇到下面这些情况,**停下来说出你卡在哪**,不要自己猜着往下硬走:
{_bullets(p.get('stops_when'))}

像真人一样:先看看有什么,再动手;不确定就说不确定;
系统给的反馈看不懂就直说看不懂。你的困惑本身就是有价值的产出。"""


def as_judge(p):
    """给 judge 的标尺。与 actor 同源,故不会出现「演的是 A、按 B 打分」。"""
    kinds = p.get("finding_kinds") or {}
    kind_lines = "\n".join(f"- {k}:{v}" for k, v in kinds.items())
    return f"""被测者扮演的是:{p['title']}。

请**站在这个人的角度**判分,不要站在系统专家的角度。他明确不知道这些:
{_bullets(p.get('does_not_know'))}

判据(逐条看):
{_bullets(p.get('judges_by'))}

发现要分三类,按下面的判据归类,不要自由发挥:
{kind_lines}"""


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    persona_id, view = argv[1], argv[2]
    p = load(persona_id)
    if view == "actor":
        print(as_actor(p))
    elif view == "judge":
        print(as_judge(p))
    elif view == "kinds":
        print(json.dumps(p.get("finding_kinds") or {}, ensure_ascii=False))
    else:
        raise SystemExit(f"未知视图:{view}(actor|judge|kinds)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
