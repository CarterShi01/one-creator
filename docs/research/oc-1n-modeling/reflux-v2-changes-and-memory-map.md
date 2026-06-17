> 📐 **设计深挖(现行设计的深背景,非现状权威)。** 现状概要见 [`../../design/learning-loop.md`](../../design/learning-loop.md);本文是完整设计/实装稿,供深读。 reflux v2 实装变更 + 记忆映射,运行态参考。

# reflux v2:改动清单 · 回流地图 · profile 模型机制

> 配套 [reflux-v2-design.md](reflux-v2-design.md)(设计)与 [ADR 0021](../../adr/0021-learning-plane-reflux-to-brain.md)。
> 本文回答三个实操问题:**改了哪些代码 · 回流到哪(物理/逻辑/维度)· profile 为什么配模型**。
> 落地状态:已实测闭环、master、native cron `oc-reflux-reflect`(周日 23:00)。

## 1. 改了哪些代码

| 文件 | 改动 |
|---|---|
| `brain-mcp/reflux.py` | 删 `build_request`/`replay`/`:8642`/urllib;`deposit` 加 `role`;加 `build_digest_by_role`/`_parse_role`;CLI 删 `replay` |
| `brain-mcp/server.py` | `reflux_deposit` 加 `role` 参数;**删 `reflux_replay` MCP 工具** |
| `brain-mcp/persona.py` | `ORCHESTRATOR_ONLY` 去掉 `reflux_replay`(10→9 门) |
| `brain-mcp/selftest_reflux.py` | 重写(role 标签 / by-role 分组 / 无 replay)17/17;`selftest_persona.py` 改 9 门 17/17 |
| `team/scripts/oc-reflux-reflect.py` | **新增**:per-role reflect 编排 + worker(`AIAgent(skip_memory=False)` + setuid 1003 + 读 profile 模型) |
| `team/scripts/oc-weekly-reflect.sh` | **删除**(:8642 wrapper) |
| `docs/oc-1n-modeling/reflux-v2-design.md` · `docs/adr/0021-*` | 设计文档新增 / ADR 改(:8642→AIAgent、分层原则、USER.md 更正) |
| `e2e/cases/extended.sh` · `e2e/CASES.md` | RF02 改成"reflux_replay 已删"回归门;`.gitignore` 加 `external/router/logs/` |
| 部署侧 | 装 `hermes-home/scripts/oc-reflux-reflect.py` + 注册 native cron |

**两个实测发现并修的实现坑**:
1. 裸 `AIAgent(model="")` 不从 profile config 解析模型 → `502 unknown provider`。→ worker 读 profile 自己 config.yaml 的 `model.default`(见 §3)。
2. agent 容器跑 **root**,但 hermes-home 属主 **1003(claude-user)**。worker 以 root 写 skill → root 属主 → 全栈读不了 + git 备份不一致 = **破坏可移植**。→ worker 子进程 **setuid 到 hermes-home owner(1003)**(root 才能 setuid;digest 临时文件 chmod 644 让降权后可读)。实测 `as_uid=1003`,skill 属主 `claude-user:claude-user`。

零 vendor patch(只 import 公开 `run_agent.AIAgent` + native cron / skill_manage / curator)。

## 2. 回流到哪:物理地点 × 逻辑维度

**两条流、两棵物理树、两个正交维度**(host `./hermes-home/` = 容器内 `/home/hermes/.hermes/`;均 git-backed 到 one-creator-notebook = 可移植):

| 回流物 | 物理地点 | 逻辑维度 | 谁写 | 共享性 |
|---|---|---|---|---|
| **高价值结论(记忆)** | `hermes-home/projects/<slug>/memory.md` | **项目(slug)** | `deposit`(brain-mcp,UID 1003) | 同项目**所有角色共享** |
| 待回放队列(中转缓冲) | `hermes-home/memories/.reflux/pending.md`(行带 `[slug][role]`) | 临时 | `deposit` 写 / `reflect` 读+rotate | brain-mcp ↔ agent 共享 |
| **skill(自进化)** | `hermes-home/profiles/<role>/skills/<类>/<skill>/SKILL.md` | **职责(profile = role)** | `reflect` worker(AIAgent,setuid 1003) | **per-role 私有,角色间不互通** |
| 用户模型 `USER.md` | —— 不写 —— | —— | **谁都不碰**(手干的≠你说的=语义错配) | 留真·人机交互 / Honcho |

**一句话:记忆回流到「项目」维度(共享);skill 回流到「profile/职责」维度(私有)。** 两维度正交,物理上分别住 `projects/` 与 `profiles/<role>/skills/`。

**为什么这样分**(ADR 0021 确立的分层原则):
- 记忆是"这个项目发生了什么"——同项目的 dev/qa/architect 都该看到 → 按**项目**共享。
- skill 是"某职责怎么干这类活"——dev 的手艺不该塞进 qa → 按**职责**私有(角色间不互通)。纯工具/通用知识(git PR / a-win 桥 / 飞书坑)绑**工具**,靠原生 `requires_toolsets` 条件激活(谁挂那工具谁激活,非角色互通)。
- 路由**确定性**:学习进哪个角色的 skill 集,看 `deposit` 带的 `role` 标签(= 卡的 assignee),**不靠 LLM 猜**。

**流程图**:
```
CC 以<role>干活 → reflux_deposit(content, role=<role>)
   ├─ 写 projects/<slug>/memory.md        (记忆·项目维度·共享)
   └─ 排进 .reflux/pending.md  [slug][role]
                  ↓ 每周 native cron(agent 容器)
   oc-reflux-reflect.py:读 pending 按 role 分组
     for 每个 role:HERMES_HOME=profiles/<role>(切到该 profile)
        AIAgent(skip_memory=False, 用该 profile 配的模型).chat(该role的digest)
          → skill_manage 写 profiles/<role>/skills/   (skill·职责维度·私有)
     rotate pending → shipped/
```

## 3. profile 为什么要配模型?在 config.yaml 么?为什么这样?

**是。每个 profile 有独立 `hermes-home/profiles/<role>/config.yaml`,内含 `model` 块**(实测 dev 的):
```yaml
model:
  default: tc-code                          # 模型名/别名(dev 用腾讯 LKEAP,便宜)
  provider: custom
  base_url: http://cli-proxy-api:8317/v1     # OC 本地路由
  api_key: local-router-key
```

**为什么 profile 要配模型 / 为什么 per-profile**:
- 一个 **profile = 一顶自包含的"帽子"**:独立 `HERMES_HOME`(= 自己的 config.yaml / SOUL / skills / memory / sessions)。config.yaml 告诉 Hermes:**这个 profile 用哪个 LLM、经哪个 endpoint、什么 key**(`hermes_cli/profiles.py`:跑某 profile = 设 `HERMES_HOME=该 profile 目录`)。
- **per-profile 是设计本意**:不同角色用不同模型(architect 配强模型、高频角色配便宜的如 tc-code)。这也是"**不锁死**"杠杆——config.yaml 是单一真相,**一行换模型/后端**,跨 40+ provider 热切。
- **OC 统一约定**:所有 profile 都 `provider: custom` → `cli-proxy-api:8317`(OC 本地路由)→ 走**计量 LKEAP/Anthropic**。刻意:① 一处统一切后端;② 永远走**计量通道,绕开订阅 OAuth**(封号红线)。

**reflect 怎么用它(2026-06-14 优化)**:
- 坑:裸 `AIAgent(model="")` **不会自动读 config.yaml 的模型**(那步解析在 CLI/gateway 里)。
- 解:reflect worker 跑在 `HERMES_HOME=profiles/<role>` 下,**主动读该 profile config.yaml 的 `model.default`(+ provider/base_url/api_key)传给 AIAgent** → 每个角色用**它自己配的模型**反思(dev=tc-code 省钱)。`OC_REFLUX_MODEL` 可覆盖模型名;读不到 config 兜底 `brain-model`。
- 实测:dev reflect 无 502、`as_uid=1003`、skill 落 `profiles/dev/skills/` 且 claude-user 属主。
