---
type: reference
status: blueprint
source: https://github.com/Growth-Kinetics/DiffMem
tags: [reference, blueprint, git-as-memory]
---
# DiffMem

🔵 **蓝本**(借思路,代码未引入)· deep-research 核查过。

「git 即记忆」的参考实现。

## 我们借什么思路
- plain-text md in git,**无 embedding / 无向量 DB**;检索靠 `grep`/`git-log`/`diff`/`blame`;`index.md` 可丢弃。
- **out-of-band consolidator**:独立触发,做 dedupe / redistribute(单文件过大才拆)/ link(扫最近 commit 接 `[[wikilink]]`)。

## 映射到本库
本库"[[markdown-as-truth|file-native]] + git 回滚"哲学的蓝本;wiki-fold 的 consolidator 思路源头之一。
