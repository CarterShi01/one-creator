---
ticket: 2026-08-04-pluggable-planner
seq: 002
side: dev
---

# 可插拔规划者 —— 更正 001:补三处 doc 漂移 + 一条方向反了的 e2e · 002 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 更正上一条?

**是。更正 001 的两点:**

1. **001 §1 写的 `one-creator@e0e55c6` 已不是最新** —— 后面又推了一个 `a885ebd`。
   请按下面 §「基于哪个 commit」拉。**部署动作没变**,001 §2 的五步照跑。
2. **001 缺了模板的「怎么算失败(以及失败时请额外贴什么)」一节。** 001 里只有零散的
   失败提示,没告诉你失败时该贴什么。本条补齐,见下面同名小节。

**001 的其余内容全部仍然有效**,不要当它作废。

## 基于哪个 commit

```
one-creator@a885ebd   = e0e55c6(ADR 0089 W0–W3)+ 本次的三处漂移修复
```

只有一个仓;本轮仍**没碰 cockpit 前端**,公网机不用发布。

## 我漏了什么(为什么要有这条)

`e0e55c6` 把 `team_commit` 放开进手面,但仓里还有三处在断言"它是座舱专属"。
**第一处最要命:一只手读到「不能 commit」就不会去试。** 那正是 `work.md:51` 那段
「先验面再下结论」教程要对抗的故障(2026-07-08 实测:工具明明在,模型背旧结论不试)。
**我把那段教程删了,却在别的文件里留下了它要对抗的那句话。**

| # | 哪里 | 原来写的 | 现在 |
|---|---|---|---|
| 1 | `docs/inner-outer-loop-contract.md` | 打工手「无 team_*,不能 commit/咨询」 | 改成实际的面,并加 ⚠️ 明说别再按旧结论推理 |
| 2 | `team/core/commands/README.md` | `/team` 行:全部工具「座舱面 :8932」 | 拆成 `team_commit` 手面也有 · `team_discuss` 座舱面 |
| 3 | **`e2e` CC03** | 断言 thin **不能** `team_commit` | **翻转**(见下) |

### CC03 为什么是"错"不是"过时"

照原样跑,CC03 会红,而它的失败信息是
**`thin persona unexpectedly allowed team_commit`** —— 读起来像一次安全回归,
实际是本轮的**预期行为**。这是最坏的一种红:它会让人怀疑代码,而不是怀疑测试。

按 ADR 0089 ⑤「不得只删不补」翻转,槽位用途(权限分层是否生效)一个字没变:

- **正断言** → thin **能** `team_commit`(这正是 0089 的核心验收「一只普通手能完成一次落卡」);
- **负断言** → 换成那条**真正还在的**边界:`team_discuss` 仍 cockpit-only(议事 ≠ 规划)。

整板失明(失明第一半)由 **CC17** 独立守着,不在 CC03。
`CASES.md` 同步更新,并修掉 CC11 里「CC03 的正向对照」这条已不成立的互指。

### 一处确认不用改

`e2e/mock/mock_brain.py` **无需改**:它只吃 `COCKPIT_SURFACE`(77)与 `PANEL_SURFACE`(43),
两者本轮都没动,且全部从 `persona` **运行时**读、没有写死的条数。
它那条 `cockpit-bot 不含 team_commit` 的断言仍然成立、也仍然应该成立 ——
**0089 没有把规划开给公网 panel。**

## 请 core 执行

```bash
cd ~/workspace/one-creator
git pull --ff-only
docker restart oc-brain-mcp oc-brain-mcp-orchestrator oc-brain-mcp-cockpit-bot
```

然后**照 001 §2 的五步跑**(面基数 → wire 16 → 普通手 `/work plan` → `planner_ref` → 整板失明)。

额外多一条(本条新增):

```bash
# CC03 现在应该以**翻转后**的形态过
bash e2e/run.sh only CC03
# 顺带确认没波及邻居
bash e2e/run.sh only CC11,CC17
```

> 命令形状按你平常跑 e2e 的写法来,我这儿跑不了 e2e(没有 hermes / 没有活 board)。
> **要点是这三个 case 都要过**,CC03 尤其 —— 它现在是 0089 的核心验收。

## 怎么算成功

- 面基数:`HAND=16 COCKPIT=77 PANEL=43`(COCKPIT 与 PANEL **必须不动**)
- thin `tools/list` = **16**,含 `team_commit`、**不含** `team_discuss`
- 一只普通手 `/work plan` **落卡成功**,不再返回 `orchestrator-only`
- `workitem_get` 里 `planner_ref` 有值;换个规划器再拆一件,两者**分得开**
- `recall_board` 整板视图在手面**仍然被拒 / 仍只回本人卡**
- `CC03` / `CC11` / `CC17` 三条 e2e 都过

## 怎么算失败(以及失败时请额外贴什么)

按 CLAUDE.md 的日志铁律:**只贴最小可诊断片段(失败命令 + 退出码 + 前后各 ~20 行)**,
token/密码/cookie/authkey/`.env` **一律打码**。分症状:

| 症状 | 额外贴什么 |
|---|---|
| `tools/list` 不是 16(或 COCKPIT/PANEL 基数变了) | 001 §2.2 那段 python 的**完整输出** + `docker ps --format '{{.Names}}\t{{.Status}}'`(确认三个容器都重启了、且都在同一版本) |
| 手调 `team_commit` 仍回 `orchestrator-only` | 该次调用的**完整返回 JSON** + `git -C ~/workspace/one-creator log --oneline -3`(判断是不是没拉到 / 没重启) |
| 手调 `team_commit` 回 `unknown tool` / `not found` | 同上,**外加** `docker logs oc-brain-mcp --tail 40` —— 这个症状指向**注册闸**,不是面定义,是本轮风险最高的一处 |
| `planner_ref` 没写进 manifest | 该次 `team_commit` 返回里的 **`warnings` 与 `planner_provenance` 两个字段原文**(它会自己说清是"板不是一活一板"还是别的),外加那件活的 `workitem_get` 输出 |
| 落卡报 `invalid subtasks` | 返回里的 **`invalid_subtasks` 数组原文**(每项带 `index`/`field`/`message`)—— 这是 W2 的新行为,大概率是计划本身不合法,不是 bug |
| `recall_board` 整板**竟然通了** | **立刻停下别继续**,贴该次调用的完整返回 + `OC_MCP_PERSONA` 环境变量。这条是 ADR 0089 能成立的**前提**,破了就要回滚 |
| e2e CC03 红 | `bash e2e/run.sh only CC03` 的**完整输出**(它自带诊断语:分得清"0089 没生效"和"议事边界破了"两种) |

## 已知风险 / 不可逆动作

**不可逆动作:无。** 本轮没有数据迁移、没有回填脚本、没有 schema 必填字段、
没有 ACL/网络改动。`planner_ref` 是**可选增量**字段,老代码忽略它照跑。
整轮就是 `git revert` + restart 三个容器即可完全退回。

风险两条:

1. **最高风险是注册闸**(`server.py`),不是面定义。面改对了但闸没跟上 =
   工具在面里、在 wire 上不出现,**失败是静默的**,调用时才 `unknown tool`。
   上表里专门给了这个症状一行。
2. **重启要三个容器一起。** 三者共用同一份 bind-mount 源码;只重启 thin 会让
   座舱/panel 跑在旧代码上。它们的面基数本轮不变,所以**基数没变 ≠ 没重启**,
   要用 `docker ps` 的 Status 确认。

## 轮到谁

球在**核心机**。按 001 §2 五步 + 本条的 e2e 一步跑完,回一条 `003-core-report.md`,
`status: done` 或 `needs-dev`。
