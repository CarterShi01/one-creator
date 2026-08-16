---
type: reference
status: in-use
tags: [reference, in-use, distillation]
---
# DragonScale Memory

🟢 **在用**(内含于 [[claude-obsidian]])· 蒸馏齿轮的规范。

claude-obsidian 内置的记忆机制规范。

## 我们借/用什么
- **Mechanism 1 = flat log-fold**:读 `wiki/log.md` 最近 2^k 条 → extractive 滚成 `wiki/folds/` meta-page,**确定性 fold-ID + 结构幂等 + count-check**。
- `wiki-fold` 实现其**有界子集**(不含 fold-of-folds 层级堆叠、不含语义去重)。

## 映射到本库
这是本库"把流水素材压成可溯源洞见"的**算法骨架**。已 headless 实测产出质量(见 `docs/notebook-learning-loop.md` §8.1)。
