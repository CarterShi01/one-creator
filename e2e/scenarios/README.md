# e2e/scenarios — 真实使用场景旅程层(与 `e2e/cases` 功能断言层互补)

> **两层分工**:`cases/*.sh` 测功能点(断言级,`run.sh dry|live` 跑);本目录测**用户旅程**
> (盲测 actor 像真人一样用,黑盒纪律)。总规划见 [`SCENARIOS.md`](SCENARIOS.md)(S0–S9)。

## 目录组织(一目了然;S0–S9 全部有目录,状态在各自 README 顶部标明)

```
scenarios/
├── SCENARIOS.md          # 总规划:S0–S9 场景表 + 旅程细纲 + 公共骨架(先读这个)
├── README.md             # 本文:目录地图 + 铁律
├── journey-fix-bug.md    # (与本轮 Mode B 工作无关的更早期设计文档,原样保留,不属于 sX 体系)
├── lib/                  # 旅程公共件(所有场景共用;只依赖 e2e/lib,绝不 import 主代码)
│   ├── actor.sh          #   盲测 actor:真 claude -p,零小抄、多轮续接、可换 MCP 面、三重成本门
│   ├── wipe.sh            #   手侧抹盘(模拟"第一次用";亦是缺失动词 `oc leave` 的原型)
│   └── journey-common.sh  #  骨架:成本门 trap / rec 记录 / has_tool / mcp 断言 helpers
│
│  第一梯队(已建 journey.sh,可跑;S1-S3 待前一场景验绿后授权编写)
├── s0-onboard/          # S0 全新接入 —— journey.sh 就绪
├── s1-team-learn/       # S1 team 管理 + learn(资源面;ack 门试攻)—— 场景卡就绪,journey.sh 待授权
├── s2-kanban-flow/      # S2 手内拆卡 → 看板 → 双手消费(流程面)—— 同上
├── s3-oc-driven/        # S3 OC 驱动产卡 + loop 消费 + 成本对账(自主面)—— 同上
│
│  第二梯队(仅场景卡,journey.sh 待第一梯队全绿后逐一授权编写)
├── s4-learning-loop/    # S4 学习闭环下半场(复利实证)
├── s5-multi-project/    # S5 一脑 N 项目并行(零串扰回归网)
├── s6-resilience/       # S6 韧性:脑挂/恢复/换机
├── s7-partner-collab/   # S7 partner 第二人协作(同板+失明边界)
├── s8-mobile-loop/      # S8 移动闭环(飞书通知→Happy 审批→续跑)
├── s9-declaration-sync/ # S9 声明变更传播(跨机版本戳漂移)
│
└── archive/
    └── 2026-07-08-exploration/   # 【归档,勿动】首轮探索(J0-J11/P1-P5 老命名),概念上=早期 S0+S1+S2
                                     混合体;报告 REPORT-2026-07-08.md 引用其运行记录,已被 sX 结构取代
```

每个 sN 目录同构:`README.md`(场景卡:目标/旅程/断言/预算/状态)+ `journey.sh`(建好后)。

产物:`e2e/report/mode-b/<run-id>/`(桶名 "mode-b" = ADR 0048 Mode B 测试总称,不是指
`archive/2026-07-08-exploration` 那个同名旧目录——两处 "mode-b" 含义不同,注意别搞混)。
每次 run 一目录:results.jsonl + steps/*.md condensed + 原始 stream-json。

## 铁律(创始人 2026-07-09 钦定)

1. **测试不碰主代码**:场景代码只准写 `e2e/` 与一次性 demo 目录;发现主代码问题 → 记 finding
   报创始人,**逐项人工确认后才修**;绝不"顺手改"。
2. **黑盒入口**:actor 只走用户可感知入口(curl 装 / `oc join` / 斜杠命令 / TUI);
   直捅 repo 内部脚本 = 作弊。
3. **每场景独立**:开跑前 `lib/wipe.sh` 抹掉上次 OC 痕迹(当第一次用);跑完清理还原,残留进报告。
4. **扮演 ≠ 自评**:Zone-0 硬断言(脚本判)+ 独立 judge(driver 会话)打易用性分。
5. **成本上限**:每场景 ≤$15,haiku 优先;三重成本门(OC_E2E_ALLOW_CC + toggle + live)沿用。
6. **7 硬门**:不 push、外发仅自通知、涉部署/凭证只测"门拦得住"。
