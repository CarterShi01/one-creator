"""Public read boundary for Goal and Area declarations.

★ **ADR 0103:真身已迁至 `goal/model.py`。** 本模块保留为**兼容转发**,
让既有消费者(`brain-mcp/_repo.goal_api()` · project 侧的外键校验)零改动。
打样收尾(G8)时删除,消费者改 import `goal.model`。

不要往这里加新函数 —— 新读面写在 `goal/manager.py` 的 `@read` 上。
"""
from goal.model import Area, Goal


def goals():
    return [g.to_dict(with_key=True) for g in Goal.all()]


def areas():
    return [a.to_dict(with_key=True) for a in Area.all()]


def goal_refs():
    return {"goal://%s" % slug for slug in Goal.keys()}


def area_refs():
    return {"area://%s" % slug for slug in Area.keys()}


def get_goal(goal_ref):
    """⚠️ 必须继续抛 `KeyError` —— 既有调用方按 KeyError 接,不是 CitizenNotFound。

    (`CitizenNotFound` 本身继承 `KeyError`,所以直接透出也成立;这里显式写出来
    是为了让"不许改成别的异常类型"这条约束在代码里可见。)
    """
    if not isinstance(goal_ref, str) or not goal_ref.startswith("goal://"):
        raise KeyError(goal_ref)
    return Goal.get(goal_ref[len("goal://"):]).to_dict(with_key=True)
