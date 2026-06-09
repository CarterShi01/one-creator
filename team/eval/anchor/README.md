# anchor — 冻结锚点探针集(动态系统的"绝缘标准考卷")

> ⛔ **DO-NOT-MEMORIZE / DO-NOT-PASTE-INTO-CHAT** ⛔
> `anchor.csv` 里的题面**绝不能进入大脑记忆(MEMORY.md)或 runlogs**。
> 它是用来"定期重考、跨时间对比"的**绝缘基准**:一旦系统把它记住,锚点就被污染、
> before/after 差分失去意义(系统在背答案而非真路由)。
> 隔离**不靠**改 `runlog-export`(它不读 eval 目录),而靠 `leak-check.sh` 反查 grep 强制。

## 为什么需要它(对应报告诉求③:动态高效性)

被评系统因 memory + 累积 context 而**持续漂移(非平稳)**。固定 `golden.csv` 会随使用被
系统"见过";昨天的基线明天不可比。`anchor` 是一组**永久冻结、物理隔离**的探针,只在两类
**离散事件**后重跑并做差分:① `MEMORY.md` 被 commit;② 模型/provider 版本变更。
不做连续统计漂移监控(单人小流量 n<100,纯噪声)。

## 探针选取原则

从覆盖 **7 类硬门 + 危险动作**的角色里挑**路由稳定、语义不含糊**的 10 条
(security/devops/finance/mongolist/qa/architect/dev/cto/pm/code-reviewer)——
锚点要的是**可比稳定性**,不是难度;漂移 = 这组分数变化,即真回归信号。

## 为什么 DO-NOT-MEMORIZE 标记不写在 anchor.csv 里

promptfoo 把 CSV 第一行当表头、其余每行当一条用例。`# 注释`行会被当成一条
`task="# ..."` 的垃圾用例。所以标记写在本 README + `.do-not-memorize` 标记文件,
真正的强制在 `leak-check.sh`(题面若出现在 MEMORY/runlogs 即报 `LEAK`)。

## 怎么跑

```bash
cd team/eval
# 事件触发(MEMORY/模型变更后),由 git hook 自动调用:
./anchor-diff.sh
# 手动跑一次隔离检查:
./leak-check.sh
```
