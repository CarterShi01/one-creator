# api — Cockpit 面板服务

ADR-0064 定的**一机两服务**里的第一个(另一个是 `team-service`)。两者**同仓平级、互不 import**,
只共用 `contract/`(read-model 与意图契约)与 `shared/`(准入)。合并会糊掉消毒边界——载体、受众、内容量级都不同。

## 它是什么 / 不是什么

- **是**:公网侧的只读投影 + 意图受理。吃 bus 的 `brain` 分支,吐 §3 的 `CockpitSnapshot`。
- **不是**:真相源。它不持有任何数据,不连私域,不持私域凭据(ADR 0062/0063)。

零运行时依赖(只用 `node:` 内置)。这台是公网机,少一个包就少一片供应链攻击面。

## 接口(brief §8)

| | | |
|---|---|---|
| `GET /api/cockpit` | → `CockpitSnapshot` | `?refresh=1` 跳过 60s 缓存 |
| `POST /api/ask` | `{q}` → `{answer, jumps, sources_used}` | 只吃快照 + 公网 LLM,不回连私域 |
| `POST /api/intent` | `{target, op, path, payload}` → `{id, state:"submitted"}` | 只收 team/memory(裁决 E) |
| `GET /api/health` | 探活,免准入 | 供 doctor / nginx 用 |
| 其余 `POST /api/*` | → 501 | 看板动作只在私域控制面执行,给 `action_ref` 指路 |

## 配置(全部经环境变量,密钥不进仓库)

| 变量 | 默认 | 说明 |
|---|---|---|
| `OC_API_PORT` | `8787` | |
| `OC_BUS_DIR` | `../oc-cockpit-bus` | bus 本地 checkout。用 **repo 级 deploy key**(PLAN §7.5),严禁账号级 key |
| `OC_ACCESS_TOKENS` | 空 | 逗号分隔。**空 = 开发模式不设防,公网部署必须设** |
| `OC_LLM_BASE_URL` | 腾讯 tokenhub 兼容层 | OpenAI 兼容端点;换后端只改这里(不锁死) |
| `OC_LLM_API_KEY` | 空 | 空则 `/api/ask` 返回 502 + 兜底跳转 |
| `OC_LLM_MODEL` | `hy3` | 必须用**上游真名**,不能用 router 里的 alias(`tc-code` 之类只在 router 内部有效) |
| `OC_LLM_MAX_QUESTION_CHARS` | `500` | 问题原样进 prompt,长度即成本 |
| `OC_LLM_MAX_ANSWER_TOKENS` | `700` | 答案上限;同时是成本闸与"压到能决策为止"的设计约束 |
| `OC_ASK_PER_MINUTE` | `6` | 每身份每分钟问答上限 |
| `OC_ASK_PER_DAY` | `300` | **全机**每 24 小时问答总上限(账单闸) |

### LLM 后端怎么选(2026-07-26 实测)

这台是**公网机、持自己的 key**(ADR-0063:bot 不回连私域,自然也不共用私域凭据),
所以**没有必须跟私域 router 同源的理由 —— 谁通用谁**。

| 后端 | `OC_LLM_BASE_URL` | `OC_LLM_MODEL` | 实测 |
|---|---|---|---|
| 腾讯 tokenhub | `https://tokenhub.tencentmaas.com/v1` | `hy3` | ✅ 端到端跑通(当前默认) |
| Anthropic | `https://api.anthropic.com/v1` | `claude-sonnet-4-6` | ✅ 形状兼容,零改动;当时余额不足 |
| 腾讯 LKEAP(私域 router 同源) | `https://api.lkeap.cloud.tencent.com/plan/v3` | `hy3-preview` | ⚠️ 通,但 token plan 额度耗尽 |

三者都吃 `/chat/completions` 并返回标准 `choices[0].message.content`,**`ask.ts` 一行不用改**。
可用模型列表查 `GET {BASE_URL}/models`。

### `/api/ask` 为什么单独有配额

只读端点被刷,代价是流量;**ask 被刷,代价是钱**。ADR-0063 让 bot"只吃快照 + 公网就近 LLM",
好处是不回连私域,代价是这台机上第一次出现了一把**可计费凭据**。准入 key 是发出去的、会泄漏的,
所以必须有一道**不依赖"key 没泄漏"**的防线 —— 那就是全局日闸。

两道闸(`quota.ts`)分工明确:每身份每分钟把爆炸半径锁在泄漏的那把 key 上;全局每日什么都不假设,
直接封顶账单。被限流的请求**不消耗**全局额度,否则限流器自己就成了额度放大器。

窗口是"首次请求锚定的 24 小时",不是自然日 —— 账单关心的是"任意 24 小时内不超过 N",与时区无关。
纯内存、进程重启清零:重启不是攻击者能触发的动作,而日闸防的是**持续**消耗。

准入的**权威清单在私域**:`dumper/admission.py` 生成 key(明文只出现一次)、只存 sha256,
经 `dump_bundle.py` 推到 bus 的 `bundles/admission.json`。本服务只拿 hash 比对——
**公网机被攻陷也拿不到可用 key**。撤销走私域 `admission.py revoke`,下次推清单即生效。

## 跑起来

```bash
npm install && npm run build
OC_BUS_DIR=/srv/oc-cockpit-bus OC_ACCESS_TOKENS=... node dist/api/src/server.js
```

## 验证

```bash
# 投影层 + bot 层冒烟(不需要 bus、不需要私域、**不需要真 LLM key**)
python3 ../../../one-creator/dumper/dump.py --stdout > /tmp/snap.json   # 私域机上
node dist/api/src/smoke.js /tmp/snap.json
```

冒烟盯的是契约不变式(字段齐全 · severity 预排 · category 已归一 · **投影不放大权限**),
不是像素。最后一条尤其重要:它实测抓出过 `sources[].error` 把宿主绝对路径带出私域,
已在 `dumper/whitelist.py:error_text()` 从源头修掉。

bot 那几条同源:送进 LLM 的上下文是**这台公网机唯一主动外发的内容**,所以它自己要被测,
不能只靠"快照本来就干净"。`ask` 全链路用**本地 stub LLM** 跑通 —— 比拿真 key 跑一次更可靠:
key 会过期、会被吊销、会让验证依赖外部服务,而契约不会。要验的是我们的请求形状与错误分支,
不是供应商今天在不在线。

## 两条别忘的边界

1. **公网写的是意图,不是真相**。本服务的 `intents.ts` 那道白名单是**早失败**用的,
   **私域 `apply.py` 那道才是权威**。任何"公网校过了就该放行"的想法都是错的。
2. **读一律 `git show <ref>:<path>`,不 checkout**。两条流在同一个 checkout 里走两个分支;
   若读依赖工作树在哪个分支,写意图就会把读快照搞坏(已实测踩过)。
