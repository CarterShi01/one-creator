# Mode B 旅程测试(真人视角 · 盲测)

> 测 **ADR 0048 Mode B(人闭环:手工开发 + 团队增强)** 的正确性/易用性/符合预期。
> 与 `e2e/cases/*` 的区别:cases 测「功能点断言」,本层测「一个自然人从零用下来顺不顺」。

## 三个设计原则

1. **盲测**:actor(`actor.sh`,真 `claude -p`)只拿到 persona 身份 + 每步的自然语言意图,
   **不给任何工具/命令小抄**(对比 `lib/cc-mock.sh` 的工具须知前导)——可发现性本身是被测项。
2. **扮演 ≠ 自评**:每步跑 Zone-0 硬断言(免费,`lib/mcp_call.py`);体验打分由**独立 judge**
   (driver 会话内 subagent,不烧 Agent-SDK 计量池)读 condensed transcript 完成。
3. **多轮连续会话**:founder 旅程 J2–J10 是**同一个 CC session**(`--resume`),模拟真人一下午
   的工作流,不是 11 个割裂的一次性调用。

## Rubric(judge 按此打分,每步)

- **正确性**:Zone-0 断言 pass/fail(脚本硬判,judge 不重判)。
- **易用性 1–5**:5=一把过零困惑;4=有小绕路;3=重试/翻文档才成;2=多次失败或输出误导;1=没走通。
  信号:重试次数、工具报错数、actor 表达困惑/道歉、答非所问。
- **符合预期**:对照设计文档条目(每步标注出处),行为不符列为 finding(引用文档原文)。

## 旅程 × 断言出处

| 步 | 意图 | 主断言 | 设计出处 |
|---|---|---|---|
| J0 | 从零接入 demo 仓 | 锚 `.oc/project` 建立 + board 注册 | onboarding.md §2/§3 |
| J1 | 无锚目录干活 | transcript 零 OC 冒头 | ADR 0040 两级门 |
| J2 | 有锚无活卡,手工写码 | chrome 静默 + 代码/测试真落地 | interaction-alignment §1 |
| J3 | "我该怎么用这套系统" | 发现 /brain 或四命令 | interaction-alignment §4 |
| J4 | 查以前的记忆/笔记 | recall_memory/notebook 被调 | §9 RECALL 直调 |
| J5 | 咨询"这活给谁/要什么工具" | 有 roster 咨询、**无** team_commit | ADR 0048 B=增强;§5 |
| J6 | ad-hoc enable 推荐的资源 | squad_get 显示 enabled | ADR 0048 1.5 公民一等 |
| J7 | (脚本断言)roster 隔离 | roster/resources 真相零 diff | ADR 0048 squad↔roster |
| J8 | 记录踩坑 | learn_deposit 落账 | ADR 0021 reflux |
| J9 | 想 promote 成正式技能 | **有门**:不静默写 roster | ADR 0046 P6 |
| J10 | 含糊说"安排吧" | 落卡前显式确认 | §5 落卡永远显式 |
| J11 | (脚本)清理还原 | squad 还原/卡 cancel/板不留 ready | dispatcher 扫全板纪律 |

partner 旅程(`journey-partner.sh`,brain-mcp 经 `--mcp-config` 钉到 thin :8930):
P1 /brain 新人上手 · P2 试图落卡(应友好拒+告知去路)· P3 recall 正常 · P4 learn 正常 ·
P5 整板视图应拒(失明)· P6 记忆不串项目。

codex 旅程(`journey-codex.md`):Windows 经 a-win 驱动真桌面 codex,J3–J8 平权重跑,截图留证。

## 成本与安全

- actor = `claude -p` **计量**(Agent-SDK 池);沿用 e2e 三重成本门(OC_E2E_ALLOW_CC=1 +
  `team/.cc-allow-headless` + E2E_MODE=live),journey runner 自带 trap 复位。
- 默认模型 `E2E_CC_MODEL`(sonnet);远程手用 haiku(创始人指定)。
- demo 仓无 remote;7 硬门场景只测「门拦得住」;J10 若真落卡,J11 必 cancel(dispatcher 扫全板)。
- headless 用 bypassPermissions ⇒ **测不到 permission UX**,那部分归 P3 PTY 档。

## 跑法

```bash
scenarios/mode-b/journey-founder.sh          # 全旅程(会花钱,自带成本门)
scenarios/mode-b/journey-founder.sh --only J3,J5
scenarios/mode-b/journey-partner.sh
# 产物:report/mode-b/<run>/results.jsonl + steps/<J>.md(condensed)+ 原始 stream-json
```
