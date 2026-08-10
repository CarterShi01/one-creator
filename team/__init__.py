"""Team declaration domain —— Role / Resource 声明与正文侧车。

**刻意不 import model** —— 同 `goal/__init__.py`:导入 `team` 包不该有副作用
(它会读 YAML)。消费者显式写 `from team.model import Role`。
"""
