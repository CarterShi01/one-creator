# ambient-as-code — 设计稿

> 体例同 [[oc-design-doc-canonical]]:模型 / 取舍 / 证据 file:line / 待决项。每理清一条就地更新标日期。
> 起草 2026-06-25。

## §0 结论

把创始人的**物理世界**(人设 / 人际 / 系统构建环境 / 投资 + 自动采集的信号)做成
**声明式、版本化、机器可读**的 single source of truth(scheme = `ambient-as-code`,实例 = `founder-ambient/`),
让大脑一个角色(`ambient-officer`)能感知它、据此帮创始人规划应对。

**glue-only**:整条栈开源已做透,OC 只缝"founder + 常驻大脑"那段空缺。真自研 = schemas + sources 声明 + 薄 runner + 一个 role;其余全骑现成件。

## §1 模型:两类真相 × 一条感知链

```
 declared/(人声明的权威真相:人设/关系意义/投资策略/系统意图)──┐
                                                                 ├─→ situational/ digest ─→ ambient-officer(感知+提案)
 sources/→snapshots/→derived/(机器采的观测快照)───────────────┘        ↑ policies/ 阈值
```

- **declared ≠ observed**:前者人手写(权威设定),后者机器采(观测)。冲突优先级 **observed > declared > notebook**。
- **ambient ≠ notebook**:notebook 记"我怎么想"(思考产出,主观),ambient 记"世界是什么"(思考输入,客观)。

## §2 开源全景(证据:为什么不自研)

三层,每层都有成熟件(2026-06-25 调研):

| 层 | 骑谁 | 来源 |
|---|---|---|
| 声明 | Home Assistant(物理 IaC)· beancount(投资)· Monica(人际)· "Context as Code"/AGENTS.md(声明 scheme 先例) | github.com/home-assistant · beancount/beancount · monicahq/monica · oreilly.com/radar/context-as-code |
| 采集 | **HPI**(人生即 Python 包)· **dogsheep**(数据→SQLite)· **ActivityWatch**(本地 lifelog) | karlicoss/HPI · dogsheep.github.io · activitywatch.net |
| 索引/感知 | Khoj(自托管第二大脑+automations)· Letta · **Graphiti**(时序 KG,facts with validity) · Cognee | khoj-ai/khoj · vellum.ai 综述 |

**关键空缺**:无项目把"founder 全维度 ambient + 可被编排大脑消费"缝成一个东西。HPI 最近(人生即代码)但停在"可 import",无大脑角色、无声明 spine、不主动规划。→ 那段 = OC 唯一要写的 glue。

## §3 取舍:对外部纯-AaC 方案的合并(2026-06-25)

外部 AI(无 OC 背景)给过一版纯 AaC 方案。取其 4、拒其 4:

**取**:① 采集↔状态解耦成 `sources/→snapshots/→derived/` pipeline;② schema-first 按 entity 拆;
③ `situational.yaml` + `context_for_brain` 作为喂大脑的具体产物;④ MCP resource 消费接口(`amb://`)。

**拒**(它不懂 OC 会重造轮子):① 它把 declared 塌进 derived —— 错,人设/策略/关系意义是**人声明**的,declared 必须一等公民;
② 它自建 `refresh:15m` daemon + policy 引擎 —— OC **骑 Hermes cron + reflect**,policy 只存声明式阈值(数据),求值 = 40 行 runner;
③ 它对隐私一笔带过 —— OC 锁 **notebook 镜像模式**(真实数据 gitignore→毕业独立私有 repo);
④ 它说"模块不跑 agent" —— OC 消费者是 roster 上的 `ambient-officer` role,不悬空。

## §4 每层骑什么(落地证据 file:line)

| 层 | 骑的现成件 | 落地 |
|---|---|---|
| 采集 | HPI/dogsheep/beancount/ActivityWatch(vendor 钉死) | `sources/VENDOR.md` + `scripts/install-sources.sh` + `scripts/adapters/*.py` |
| 归约/refresh | Hermes cron `--no-agent --script`(ADR 0019:143 / oc-reflux-reflect.py:11) | `scripts/refresh.py` + `scripts/register-cron.sh` |
| 态势 digest | reflect 范式(learning-lines Line B) | `scripts/reflect.py` |
| policy 求值+规划 | roster `ambient-officer` role(copy oc-revolution) | `team/core/roster.yaml` + `team/core/roles/ambient-officer.md` |
| 消费 | 独立 MCP server,FastMCP+Streamable HTTP(同 brain-mcp:server.py:68) | `oc-ambient/server.py`(resources `amb://`) |
| 一致性/CI | consistency-invariants-as-ci(schema↔state 漂移即红) | `scripts/validate.py` 入 `run-selftests.sh` |
| 隐私 | notebook/hermes-home 镜像(.gitignore + 毕业 repo) | 根 `.gitignore` founder-ambient 段 |

## §5 隐私(撞红线,硬规则)

one-creator → GitHub。提交的**只有 glue**(scheme/schemas/模板/sources 声明/adapters/docs)。
真实数据(`declared/*.local.md` · `snapshots/` · `derived/` · `situational/*` · `policies/*.local.yaml`)
**绝不进 git**(撞 [[core-exposed-security-zoning]])。数据长起来 → 毕业独立私有 repo `founder-ambient-data` + 容器挂载。

## §6 待决项

- [ ] `reflect._cmp` 的 `stale_for`:真实 timestamp diff(现占位返回命中结构)。
- [ ] `refresh.reduce_to_state`:各 domain 真实归约(beancount inventory→positions;github→active_projects)。
- [ ] `oc-ambient` 容器化常驻(compose 一个 service,:8933 tailnet)+ 注册进 config.yaml mcp_servers。
- [ ] `ambient-officer` 的 `{mcp: oc-ambient}` binding 要 oc-ambient 先注册才能 install-team 物化。
- [ ] declared 真实数据接入顺序建议:person(零依赖)→ portfolio(beancount)→ workspace(github)→ relations(Monica?)。
- [ ] 是否写 ADR 收编(ambient-as-code 作为新 standard 层,平行 adr/records)。
- [ ] MCP resource 是否够,还是要给 ambient-officer 加一个 `plan` tool(读+出提案一步)。
