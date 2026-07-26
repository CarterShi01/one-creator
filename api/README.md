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
| `OC_LLM_BASE_URL` | 腾讯 LKEAP | OpenAI 兼容端点;换后端只改这里(不锁死) |
| `OC_LLM_API_KEY` | 空 | 空则 `/api/ask` 返回 502 + 兜底跳转 |
| `OC_LLM_MODEL` | `hy3-preview` | |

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
# 投影层冒烟(不需要 bus、不需要私域,喂一份快照 JSON 即可)
python3 ../../../one-creator/dumper/dump.py --stdout > /tmp/snap.json   # 私域机上
node dist/api/src/smoke.js /tmp/snap.json
```

冒烟盯的是契约不变式(字段齐全 · severity 预排 · category 已归一 · **投影不放大权限**),
不是像素。最后一条尤其重要:它实测抓出过 `sources[].error` 把宿主绝对路径带出私域,
已在 `dumper/whitelist.py:error_text()` 从源头修掉。

## 两条别忘的边界

1. **公网写的是意图,不是真相**。本服务的 `intents.ts` 那道白名单是**早失败**用的,
   **私域 `apply.py` 那道才是权威**。任何"公网校过了就该放行"的想法都是错的。
2. **读一律 `git show <ref>:<path>`,不 checkout**。两条流在同一个 checkout 里走两个分支;
   若读依赖工作树在哪个分支,写意图就会把读快照搞坏(已实测踩过)。
