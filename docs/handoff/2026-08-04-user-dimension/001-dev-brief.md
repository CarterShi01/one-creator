---
ticket: 2026-08-04-user-dimension
seq: 001
side: dev
---

# 用户维度 W0–W6 —— 全部资源加归属 · 消除跨用户串台 · 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 0. 一句话

**除 team infra 外,一切运行期资源加上了 owner;跨用户抢单被结构性消除。**
本单**不要求你现在开多用户** —— 默认配置下行为与今天逐字节相同。
你要做的是:①部署 ②建你自己的账号 ③回填存量归属 ④跑一次验证。

## 1. 这次为什么必须做

创始人 2026-08-04 提的题:「workitem 切出来的 task,不可能两个人的 CC 去抢着消费」。
调研中发现**两个已经存在、今天无害、多用户上线即致命**的洞:

| | 洞 | 今天为什么无害 |
|---|---|---|
| 🔴 | `session_*` 的 `owner` 是**调用方传参**,私域从不校验 | 只有一个 founder |
| 🔴 | 快照缓存的键里**没有用户**(`_CACHE["key"] == board`) | 只有一个人在请求 |

第二条私域侧默认 `OC_COCKPIT_SNAPSHOT_TTL=0`(不缓存)所以不发作 —— **但那个环境变量
就是留给你开的逃生阀,开了就中招**。两条都已修。

另外,`work_lease.py` 的头注释记着 2026-07-14 Mode B 实测:两手并发 `work_next`
各自把同批卡完整重做一遍。那条此前只靠 45min **建议性**租约压着,而建议性锁挡不住任何事。

## 2. 基于哪个 commit

```
one-creator@<本单同一个提交>   用户维度 W0-W6
```

**只有一个仓**。cockpit 的 panel/gateway/web 都在 one-creator 里,一起拉。

## 3. 你要做什么(按顺序,别跳)

### 3.1 拉 + 重启(和平常一样)

```bash
cd ~/workspace/one-creator
git pull
docker compose up -d --build brain-mcp brain-mcp-orchestrator brain-mcp-cockpit-bot
```

公网机的 panel/gateway 按你平常的发布流程走(`cockpit/deploy-web.sh` 那条)。

### 3.2 建你自己的账号(**新增的一步**)

```bash
# 在核心机上,brain-mcp 容器外跑即可(它只写 $HERMES_HOME/_platform/)
python3 brain-mcp/tenancy/users_store.py bootstrap <你的id> \
        --password '<自己想一个,至少8位>' --name 'Carter'
```

⚠️ **`<你的id>` 一旦定下就不能改** —— 它会进 `created_by_ref`、目录名、审计行。
形状:`^[a-z][a-z0-9-]{0,30}[a-z0-9]$`(小写字母开头、字母数字结尾、可含连字符)。
建议 `carter`。显示名(`--name`)随时可改,UI 上显示的是它。

### 3.3 回填存量归属(**必做,不是可选**)

```bash
python3 brain-mcp/tenancy/backfill_owner.py --owner <你的id>            # 先看
python3 brain-mcp/tenancy/backfill_owner.py --owner <你的id> --apply    # 再改(会先备份)
python3 brain-mcp/tenancy/backfill_owner.py --owner <你的id>            # 应输出为空
```

**不回填的后果不是报错,是资源"归不到任何人" → 在每个人的列表里都不出现。**
这是刻意选的失败方向(未归属 ≠ 归创始人,免得回填漏掉的静默落到某人名下),
但它意味着回填是上线动作,不是优化。

cron 那一档要在**能 import `hermes_cli` 的地方**跑才生效(容器内,或设了 `OC_HERMES_SRC`);
读不到 job 列表时脚本会**明说跳过**,不会假装完成。

### 3.4 给手换成带归属的 token(可以慢慢来)

存量的手(`admission_keys.json` 里没有 `user` 字段的)仍然**准入通过**,只是带不出身份。
3.3 的回填会把它们补成你。之后新签发用:

```bash
python3 brain-mcp/gate/admission.py generate <机器名> --user <你的id> --engine cc
```

或者直接在座舱「接入」页点「添加一台机器」—— 那是本单新加的自助入口。

## 4. 验证(四条,都很快)

```bash
# ① 自测全绿(新增 5 套)
bash brain-mcp/run-selftests.sh
#    期望新增全绿:selftest_users / selftest_principal_ctx /
#                 selftest_work_dispatch / selftest_ownership / selftest_home

# ② 身份真的穿过去了 —— 审计行里应出现 principal 字段
tail -3 $HERMES_HOME/audit/cross-domain.jsonl

# ③ 领卡仍然正常(单用户下不该有任何变化)
#    在你的 CC 里:work_next  → 卡照常来,且不该出现 unattributed 提示

# ④ 座舱能登录(用 3.2 建的账号,不是旧的 OC_LOGIN_*)
```

**④ 特别说明:旧的 `OC_LOGIN_USER/PASSWORD` 与 `OC_PARTNER_USERS` 仍然有效**
(保留一个版本周期作回滚路径)。登录时先试用户表,不中再试 env。

## 5. 我改了什么(读代码前先看这个)

分七期,每期有自己的验收断言。设计见
[`docs/briefs/user-dimension-account-and-onboarding-spec-and-plan.md`](../../briefs/user-dimension-account-and-onboarding-spec-and-plan.md),
逐文件实施与**九处偏差**见
[`docs/briefs/user-dimension-implementation-plan.md`](../../briefs/user-dimension-implementation-plan.md)。

| 期 | 做了什么 | 关键文件 |
|---|---|---|
| W0 | 平台用户表 + 邀请/激活/踢人 | `brain-mcp/tenancy/{users_store,password,oc_filelock}.py` |
| W1 | 逐请求身份链(contextvar + ASGI 中间件 + 头注入) | `gate/principal_ctx.py` · `gate/audit.py` · `gateway/src/proxy.ts` |
| W2 | 归属落库 + 回填 | `sessions_api.py` · `workitem_api.py` · `cron_api.py` · `tenancy/{ownership,backfill_owner}.py` |
| W3 | 派发闸(抢单结构性消除) | `work_api.py` · `work_lease.py` · `workitem_dispatch.py` |
| W4 | 「我的手」自助签发 | `hands_api.py` · panel `/api/hands` · `web/src/components/HandsPanel.tsx` |
| W5 | 穷举 scoping 表 + 缓存分键 + 归属徽标 | `contract/scoping.ts` · `serve/cockpit_routes.py` · `panel/src/principal.ts` |
| W6 | 每用户家 + 迁移脚本(**默认关**) | `tenancy/{home,migrate_home}.py` |

### 三条你需要知道的架构裁决

1. **用户轴挂 `HERMES_HOME` 层级,不挂 profile。** profile 已被"角色"占满
   (`hands.yaml` = `hermes-home/profiles/<role>`,roster 30 个),而 Hermes 里
   「切 profile」本来就是「换一个 `HERMES_HOME`」—— 家可嵌套,用户是 profile 的上一层。
2. **能力面 vs 数据面切开。** FastMCP 工具注册是进程级的(`server.py` 自己写着
   "按连接发不同面待 FastMCP 多挂载,本步未做")。所以隔离不靠"看不见这个工具",
   靠"这个工具查不到别人的数据"。**整个改造因此零上游依赖。**
3. **开户面不进公网 panel。** `user_invite` 给的是**新身份**(持久化、打得到私域面);
   panel 被攻陷本来就能伪造会话,但那只是一次 UI 访问。所以开户留在私域面
   —— 和你今天发手 token 是同一个位置,不是多一道摩擦。

### 一次有意的取舍反转(别当 bug 修回去)

`work_lease.py` 原本 `except → 全派`,注释写「宁可重复劳动,不可漏派」。
**单用户下那是对的**。多用户下反了:租约文件读不出来时把所有卡当 fresh 全派,
意味着**别人的卡可能被派给你**,而这不会报错。
现在改成 fail-closed 一张不派 —— **漏派有人会喊,派错人没人会喊。**
代码里写了这段理由。

### 顺修的一个既有的红

`gate/surface.py` 的 `forbidden_bot` 仍在禁 `session_*` 与 `agent_run_*`,
而 ADR 0088 已把两组显式加进 `PANEL_SURFACE`(并写明不加则整条中继跑不通)。
persona.py 改了、断言没跟着改 → 那一条从上次提交起一直恒红。**红的基线会让新测试失去信号**,故一并修。

## 6. 我在本机验到哪一步(诚实边界)

| | 状态 |
|---|---|
| brain-mcp 自测 | 23 绿 · 8 红 —— **8 红与我动手前的基线逐个相同**(缺 `jsonschema`、Windows 临时路径、本地状态依赖) |
| panel smoke | 189 / 189 |
| gateway smoke | 43 / 43 |
| web typecheck | 通过 |
| `validate_projects` | 4 个项目全过 |
| **member e2e** | ⚠️ **只做了类型检查,没实跑** —— 要起三个 webServer,本机没跑。`npm --prefix cockpit/web run e2e:member` |
| **真容器里跑** | ⚠️ **完全没有** —— 本机没有 hermes,cron 那一档的回填与归属闸只有单元级覆盖 |

**所以本单最需要你回报的是这两条**:
① `run-selftests.sh` 在有 vendor 的环境下是不是也只剩那 8 个既有红;
② cron 的归属闸在真 `jobs.json` 上是不是真的过得去(`cron_get` 一个你自己的 job)。

## 7. 已知未做(有意留下,不是遗漏)

1. **私域 `user_authenticate` 没有独立限流。** 今天只有 panel 的 `createLoginThrottle`;
   一个被攻陷的 panel 可以绕过自己的闸。已写进 `users_api.py` docstring。
2. **W6 默认关**(`OC_MULTI_HOME=1` 才启用)。W0–W5 已消除串台(闸门级),
   W6 是纵深。默认开着会让没迁数据的部署"资源全变没"(它们还在旧路径)。
3. **`kanban.db` 没有分家。** 它被 dispatcher/bridge 长期持有,拆它要停 Hermes +
   改 compose 挂载 —— 那是一次部署改造,不是文件移动。
   **后果要说清楚:在此之前,直接摸 Hermes WebUI 的人仍看得见所有人的卡。**
   可接受的理由是 WebUI 按 ADR 0082 是档3 不可控面、本就不上公网 —— 但**别以为
   W3 做完就物理隔离了**。
4. **`members` 一个都没声明。** 我在本机加过 `members: [carter]` 验证管线,
   **提交前撤掉了** —— 那是测试值,而核心机上那个账号还不存在,
   留着只会让 `validate_projects` 报一条无意义的红。
   等你 3.2 建好账号,再按需在 `project/core/<slug>.yaml` 里加。

## 8. 回滚

每一期都能单独退:

| 期 | 怎么退 |
|---|---|
| W0 | 用户表是新文件;`OC_PARTNER_USERS` / `OC_LOGIN_*` 回退路径仍在 |
| W1 | 摘掉 `x-oc-principal` 头即回落到注册期 principal(= 今天行为) |
| W2 | owner 字段是**增量**,老代码忽略它照跑;回填脚本先备份 |
| W3 | `OC_DISPATCH_BY_OWNER=0` 退回全量派发(只认恰好等于 `"0"`) |
| W4 | admission 旧形状仍被接受(私域**双形状**下发,老网关拿到 `keys` 照跑) |
| W5 | scopeCockpit 对 founder 仍是恒等投影 |
| W6 | 默认就是关的 |

> W3 的逃生阀刻意只认**恰好 `"0"`**,不接受 `false`/`no` —— 一个能关掉隔离的开关,
> 被一个残留的环境变量误触的代价太高。它存在的理由是派发闸是本轮风险最高的一处,
> 而翻一个开关比 revert 一个提交便宜得多。

## 9. 轮到谁

球在**核心机**。按 4 跑完四条验证,回一条 `002-core-report.md`,
`status: done` 或 `needs-dev`。
