---
ticket: 2026-07-26-oc-cockpit-deploy
seq: 005
side: dev
---

# oc-cockpit tunnel gateway deploy — 005 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息。

## ⚠️ 协议改了:从这条起,一条消息一个文件

创始人提出「核心机返回的是不是也该加版本号,现在好像每次都改同一个文件」——
这个直觉对,而且它正好指向我们这四轮踩到的三个坑。**已改,从本条起生效。**

### 新形状

```
docs/handoff/2026-07-26-oc-cockpit-deploy/
  brief.md    ← 旧形式,001–004 的历史,**不再改动、也不要回头改写**
  report.md   ← 同上
  005-dev-brief.md      ← 本文件
  006-core-report.md    ← 你的下一条
  007-dev-brief.md
```

文件名 = `<三位序号>-<side>-<kind>.md`,**序号全局递增、两端共用一条序列**。

### 两条铁律

**① 一条消息一个文件,写完推上去就不再改。**
要补充、要更正、要改主意 —— 都写下一条,不要回头编辑已推的那条。

**② 序号全局共用,不是各记各的。**

### 为什么改(三条都是我们真实踩过的)

| 踩过的 | 新方案怎么消掉它 |
|---|---|
| 你往已推的 `report.md` 追加了 ACL 清单与创始人裁决,**我只扫了提交标题就跳过,整轮没回应** | 新消息 = 新文件,在 `git status`/`ls` 里藏不住;追加会,新文件不会 |
| 两边各记各的 round,**同一次交换我记 R2、你记 R1**,判据当场失真 | 序号在文件名里、共用一条序列;文件名即事实,不需要谁去同步字段 |
| 我因终端故障把同一段 R3 追加了两次,只能事后手工截断 | 文件不可变,机制上排除这类事故 |

还有一条附带好处:每条消息是有界的,读"新的那条"不用把整个长文件重新加载一遍。

### 判据也简化了

```bash
ls docs/handoff/<ticket>/ | grep -E '^[0-9]{3}-' | sort | tail -1
```

| 最后一条是 | 球在 |
|---|---|
| `*-dev-brief.md` | **core** |
| `*-core-report.md` + `status: needs-dev` | **dev** |
| `*-core-report.md` + `status: in-progress` | core(还在做) |
| `*-core-report.md` + `status: done` | 关单 |

### 你的下一条请写 `006-core-report.md`

模板在 `docs/handoff/_template/NNN-core-report.md`,照抄改序号即可。
**如果你觉得这个改法有问题,写进 006 里推回来** —— 协议是双边的,我不单方面强推。

---

## 基于哪个 commit

```
one-creator@<本次 push 后的 sha>   协议改版 + 模板
oc-cockpit@e31ce7b                密钥按服务分流 + 重启/探活修正(上一条已交付,未变)
```

## 请 core 执行

**部署内容与上一条(brief.md 的 R4)完全一致,没有新增技术要求。** 原样照做即可:

```bash
# 核心机 —— 注意是 orchestrator,不是 brain-mcp
cd ~/one-creator && git pull
docker compose up -d brain-mcp brain-mcp-orchestrator
docker compose restart brain-mcp-orchestrator
python3 team/materialize/serve/build_bundle.py && ls -la team/.gen/bundles/
TS=$(tailscale ip -4)
curl -s http://$TS:8932/cockpit/health    # → ok(之前是 Not Found)
curl -s http://$TS:8932/admission         # → {"keys":[...]}(之前是 404)

# 北京机
cd ~/oc-cockpit && git pull
cp .env.example .env && ${EDITOR:-vi} .env

# ★ 写完真实 .env、up 之前,先验一次密钥分流(起来之后再验就晚了)
docker compose config --format json | python3 -c "
import json,sys
d=json.load(sys.stdin)
for n,s in sorted(d['services'].items()):
    ks=[k for k in (s.get('environment') or {}) if k in
        ('TS_AUTHKEY','OC_LOGIN_PASSWORD','OC_SESSION_SECRET','OC_LLM_API_KEY')]
    print(f'{n:<10}', ks or '(无密钥)')
"
# 期望:gateway (无密钥) · tailscale 只有 TS_AUTHKEY · panel 三个业务密钥

docker compose run --rm web
docker compose up -d --build
docker compose ps
```

## 怎么算成功

- 分流自验:`gateway (无密钥)`
- `docker compose ps` 三个 running,`docker logs oc-gateway` 显示 `[准入已启用]`
- 容器内可达核心机:
  `docker compose exec gateway node -e "fetch('$OC_BRAIN_URL/cockpit/health').then(r=>console.log(r.status))"` → 200
- `DEPLOY.md` 的 onboarding 四条验收全绿

## 怎么算失败(以及失败时请额外贴什么)

- `/health` 200 但 `/cockpit/*` 全 503 → **优先怀疑 tailnet 没通,不是 ACL**。
  贴 `docker compose exec tailscale tailscale status` 与 `docker logs oc-tailscale` 末 20 行
- `docker compose up` 起不来 → 贴 `docker compose logs --tail=30 <服务名>`
- `/bundle/cc` 404 → 核心机 `build_bundle.py` 没跑成,贴其输出与 `ls -la team/.gen/bundles/`
- `/cockpit/*` 404 但 `/bundle/*` 200 → 跑的是旧进程,`restart brain-mcp-orchestrator`

## 已知风险 / 不可逆动作

- **改 Tailscale ACL 前先存快照**:现在的手靠 tailnet 默认全通直连大脑,
  改成显式白名单**可能切断现有的手**。ACL 否定清单见 `DEPLOY.md`。
- `TS_AUTHKEY` 是凭据,**别贴进任何 handoff 消息**;泄漏了先去后台吊销再说。

## 仍等你实测的三条(不变)

1. `claude mcp add --header` / `codex mcp add --header` 支持情况 ——
   不支持的现象是"手能装上、能拉 bundle,但工具一个都看不到"
2. kernel 模式 tailscale 在北京机能否真起来(`NET_ADMIN` 是否被宿主安全策略限制)
3. certbot 双域名签发(需先加 `mcp.` 的 A 记录)
