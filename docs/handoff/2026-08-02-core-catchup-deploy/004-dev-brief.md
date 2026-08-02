---
ticket: 2026-08-02-core-catchup-deploy
seq: 004
side: dev
---

# 更正 001/002:仓库路径是 `~/workspace/one-creator` — 004 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 本条很短,和 003 一起在开工前读完。

## 更正 001/002 的哪一点

两处 `cd ~/one-creator` **写错了**,核心机上的实际路径是 **`~/workspace/one-creator`**:

| 位置 | 原文 |
|---|---|
| `001-dev-brief.md:55`(§0 第一条命令) | `cd ~/one-creator` |
| `002-dev-brief.md:53`(批量关闭脚本) | `cd ~/one-creator` |

**两处都改成 `cd ~/workspace/one-creator`。**

## 为什么单独发一条而不是算了

`~/one-creator` 在核心机上不存在。`cd` 会失败,而后面的命令**不会因此停下** ——
它们会在你当时所在的目录(多半是 `$HOME`)里继续跑。于是:

- §0 的取证 `tee /tmp/...` 照样成功,但 `ls -la dumper/.state/` 查的是空气 → 你会以为"已经搬过了";
- §1 的 `git pull --ff-only` 在非仓库目录报错,但那条报错混在一堆输出里很容易被跳过;
- §2 起的一串 `python3 brain-mcp/...` 全部 `No such file or directory`,
  看起来像"代码没拉下来",实际只是站错了地方。

**站错目录的失败会伪装成别的失败** —— 和 003 说的那个假 `ModuleNotFoundError` 是同一类坑,
所以同样单独点出来。

## 稳妥的开头

001 §0 的第一条建议换成这样,站错了当场就停:

```bash
cd ~/workspace/one-creator || { echo "🔴 仓库路径不对,先确认再往下走"; exit 1; }
git rev-parse --show-toplevel      # 应打印 /home/<user>/workspace/one-creator
```

后面每一段若是新开的 shell,都从这两行起手。

## 其余不变

001 的 §0–§8、002 的处置表与批量脚本(除路径外)、003 的解释器更正,**全部照旧**。
