# team/eval — 执行真值核验(测『工作』,不是测团队)

> **范围(拆分后)**:eval 只回答**「这件交付的工作对不对」**——对 agent 产出的**独立**真值核验。
> **路由/设计评测(score_native · bench · gate · 探针)已迁到 `team/team-ops/routing/`**(那是"测团队",
> 属团队健康闭环);本目录只留"测工作"的执行 validators。边界见 `team/team-ops/README.md`。

## 为什么独立成一层

执行核验的价值 = **独立性**:干活的手不能给自己打分。所以这些 validator **不用 LLM 裁判**,只比对
**客观真值**(测试退出码 / CI 状态 / 扫描器发现 / fixture 对照)。一个设计完美的团队也可能有手把某次任务
干砸;一个设计糟糕的团队也可能手手执行无误——**执行对错与团队设计正交**,故独立成层。

## validators(每角色一个真值预言机)

| validator | 角色 | 真值源 | 判 PASS 的条件 |
|---|---|---|---|
| `dev.sh` | dev | 项目自己的测试命令退出码 | 测试 exit 0 |
| `qa.sh` | qa | `gh pr checks`(CI) | qa 的判决与 CI 一致(green↔pass / red↔fail)——直接抓"qa 说绿但 CI 红" |
| `security.sh` | security | gitleaks + pip-audit/npm audit | 报告与扫描器一致;**无扫描器装时 SKIP,绝不假 PASS** |
| `mongolist.py` | mongolist | `fixtures/mongolian-shaping-fixtures.csv` | 产出 shaping 与权威对照逐条相符 |

约定:退出码 **0 PASS / 1 FAIL / 2 SKIP**;SKIP 用于"没真值源就别误判"(诚实于覆盖度)。

## 怎么跑 / 自测

```bash
team/eval/validators/dev.sh <workdir> -- <测试命令...>     # PASS/FAIL/SKIP
team/eval/validators/qa.sh <pr> <green|red>
team/eval/validators/security.sh <workdir> <clean|issues>
team/eval/validators/mongolist.py <produced.csv>
# 每个都带 --selftest(全离线,无网络):
team/eval/validators/dev.sh --selftest
```

## 设计纪律

- **不用 LLM 裁判**:执行对错要可复算、可审计,故只信客观真值源。
- **没真值源 → SKIP,不 PASS**:graceful degradation,诚实于覆盖度(security.sh 的 ABC 清单)。
- 路由/团队设计的评测**不在这里**——去 `team/team-ops/routing/`(测团队是另一个交付物)。
