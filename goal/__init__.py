"""Goal and Area declaration domain.

ADR 0103:读门就是 `goal.model` 的类,`api.py` 已删。
**这里刻意不 import model** —— 导入 `goal` 包不该有副作用(它会读 YAML)。
消费者显式写 `from goal.model import Goal`。
"""
