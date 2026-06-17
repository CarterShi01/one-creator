> 📐 **设计深挖(现行设计的深背景,非现状权威)。** 现状概要见 [`../../design/learning-loop.md`](../../design/learning-loop.md);本文是完整设计/实装稿,供深读。 reflux v2 完整设计稿(ADR 0021)。

# reflux v2 设计:学习闭环回脑(缺口#1)

> 取代 reflux v1 的 `:8642` 后门(审计判 reinvented-wheel + lock-in)。判据见 [README.md](README.md) §2/§5-P1、[oc-vs-hermes-audit.md](oc-vs-hermes-audit.md) 严重度1。
> 一句话:**主脑用文档化的 `AIAgent(skip_memory=False)` 程序化运行,无人值守地从副脑(CC)的对话自进化——记忆按项目共享、skill 按职责私有,全走官方缝,零 vendor patch。**

## 一、两半清楚切开(核心洞见)

| 半 | 谁做 | 何时 | 落哪 | 共享性 |
|---|---|---|---|---|
| **记忆**(项目实质/结论) | `deposit`(已有,brain-mcp) | CC 会话末(hook 提醒) | **共享** project 记忆 `hermes-home/memories/projects/<slug>/`(scope=project) | 同项目所有角色可见 |
| **skill 自进化**(可复用做法/坑) | `reflect`(新,agent 容器) | 每周 cron | **该角色** profile 的 `hermes-home/profiles/<role>/skills/`(skill_manage) | **不互通**(按职责) |

- 记忆那半 **v1 已经对**(deposit 写 scope=project,可移植 git);v2 不动它,只加 `role` 标签(供 reflect 分组)。
- skill 那半是 v2 的实质:在**每个角色 profile 下**各跑一次 reflect,让主脑用原生 `skill_manage` 把该角色这周的学习沉淀成**该角色自己的** skill。
- **USER.md(用户模型)谁都不碰**——手干的≠你说的,语义错配(审计已点名);用户模型留给真·人机交互 / 日后 Honcho。

## 二、机制

```
[常开] reflux_deposit(MCP, brain-mcp 容器)
   CC 会话末把高价值结论 → 共享 project 记忆(scope=project, slug)+ 排进 pending,带 [slug][role] 标签
        pending 队列:hermes-home/memories/.reflux/pending.md(brain-mcp 与 agent 共享同一 hermes-home)

[每周·无人值守] native Hermes cron(--no-agent --script,跑 agent 容器)
   oc-reflux-reflect.py:
     1) 读 pending,按 [role] 分组
     2) for 每个有学习的 role:
          HERMES_HOME = hermes-home/profiles/<role>          # ← 钉到该角色 profile
          AIAgent(skip_memory=False, quiet_mode=True,
                  session_id=oc-reflux-<role>).chat(框架词 + 该role的digest)
            └─ 框架词:"把本周这些经 CC 干的活里【可复用的做法/教训/坑】用 skill_manage
                       沉淀成或更新你(本角色)的 skill;只记会改变未来决策的;
                       不要更新 USER.md / 用户画像。"
            └─ 主脑在一次 memory-enabled 真轮里:skill_manage → 落 profiles/<role>/skills/
               (+ curator 之后 7 天自动治理这些 created_by:agent 的 skill)
     3) rotate pending → shipped/(可回滚不删)
```

## 三、为什么这是"零入侵 + 薄 glue"
- **零改 Hermes 源码**:reflect 只 `import run_agent.AIAgent` 调用**文档化公开 API**(`skip_memory` 是文档化构造参数,`python-library.md:322`,我们 pin 的 `run_agent.py:398` 实测在),+ 用 native cron + native skill_manage + native curator。
- **比 v1 更干净**:删掉对 `api_server.py:1010` 内部默认值的耦合(那是 v1 唯一的软入侵)。**v2 一个 patch 都没有**。
- **per-role skill 落位是原生的**:每个角色本就是独立 profile(`hermes-home/profiles/<role>/skills/`),hermes-home 整体 git-backed → skill 既按职责私有、又可移植。无需新造 skills-as-code 结构。

## 四、改动清单
1. **`brain-mcp/reflux.py`**:删 `build_request` + `replay`(:8642 POST);保留 `deposit`/`build_digest`/`_rotate_pending`;`deposit` 加 `role` 参数(pending 行 → `(stamp) [slug][role] ...`);`build_digest` 支持按 role 分组。
2. **`brain-mcp/server.py`**:`reflux_deposit` 加 `role` 参数;**删 `reflux_replay` 工具**(reflect 改由 cron 脚本驱动,不再是 MCP 工具)。
3. **`team/scripts/oc-reflux-reflect.py`**(新):上面的 per-role reflect;`--dry-run` 只构造不调 AIAgent;经 install 投影到 `hermes-home/scripts/`。
4. **cron**:`hermes cron create --no-agent --script ~/.hermes/scripts/oc-reflux-reflect.py`(显式 `--board`);退役旧 `oc-weekly-reflect.sh` 的 :8642 路径。
5. **`brain-mcp/selftest_reflux.py`**:删 replay/build_request 用例;加 role 标签 + 按 role 分组 digest + reflect `--dry-run` 用例。
6. **`docker-compose.yml`**:可去掉 `OC_REFLUX_BASE_URL`(:8642 目标)——不再用。
7. **ADR 0021**:改成本设计;落"记忆按项目共享 / skill 按职责私有 + as-code 可移植"分层原则。

## 五、记忆/技能分层原则(写进 ADR)
- **记忆按"项目"分层**(不按角色):project 记忆是同项目所有角色的共享层(scope=project,brain 单一 hermes-home);跨项目事实才上浮 global MEMORY(write_approval 门);**绝不**把项目细节灌 global(头号反模式)。
- **skill 按"职责/工具"归属,角色之间不互通**:角色 skill 落该角色 profile;纯工具/通用程序知识(git PR 流程 / a-win 桥 / 飞书发版坑)绑**工具**,靠 Hermes 原生 `requires_toolsets` 条件激活(谁挂那工具谁激活,非角色互通)。
- **一律 as-code 可移植**:skill/记忆都在 git-backed 的 hermes-home(或 team/ 源经 install-team 投影),**不锁在 runtime profile**。
- **路由确定性**:学习进哪个角色的 skill 集,看 deposit 时带的 `role` 标签(=卡的 assignee),不靠 LLM 猜。

## 六、测试
- 离线 selftest:deposit(带 role)→ 共享 project 记忆 + pending 带 [role];build_digest 按 role 分组;reflect `--dry-run` 正确分组+构造框架词、不发。确认 `build_request`/`replay`/`:8642` 全删干净。
- agent 容器:reflect `--dry-run` 实跑(能 import AIAgent、能定位各 role profile home)。
- 一次 guarded 真跑:对一条 test deposit 跑真 reflect,验证对应 role profile 的 `skills/` 出新 skill,然后清理。

## 七、暂缓(诚实标注)
- **无人值守 = 已解**(本设计就是 B:cron + AIAgent skip_memory=False,不依赖你进 OC chat)。
- 可选 P2:`pre_llm_call` hook —— 你真去 webui/Hermes 聊时顺带注入 pending,做即时消化的额外通道(bonus,非必需)。
- 跨项目事实自动上浮 global 的判定,先保守(deposit 显式 scope=global 或人工),不让 reflect 自动写 global,避免污染。
