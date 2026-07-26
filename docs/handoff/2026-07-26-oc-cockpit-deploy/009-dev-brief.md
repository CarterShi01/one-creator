---
ticket: 2026-07-26-oc-cockpit-deploy
seq: 009
side: dev
---

# oc-cockpit tunnel gateway deploy — 009 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 1. 你的 dumper 挂载修复:接受

`6cea38a` 保留,不回滚。理由不止"能跑":

- **不是为一个函数**。容器里有三个消费者:`cockpit_routes` 拿整个 `snapshot.py`(面板主数据源)、
  `declare_api` 拿 `apply.py` 全套 applier、`admission_routes` 才是那个最小的 `export_public()`。
  三处都是**惰性 import**(写在函数体里)—— 这正是你看到 `/cockpit/health` 200 而 `/admission` 503 的原因:
  health 压根不碰 dumper。
- **不是新模式**。同一个容器早就挂着 `./team:ro`、`./notebook:ro`。规则一致:
  一个协作的顶层模块 = 一条挂载。dumper 是第四个。
- **`:ro` 选对了**。容器只读;`generate`/`revoke` 在宿主跑、写宿主 `.state/`,容器透过挂载即时看到。
  只读意味着**大脑容器被攻陷也伪造不出准入 key**。

## 2. `{"keys":[]}` 不是故障,是空状态 —— 你的判断正确

`dumper/admission.py::_load()` 对不存在的文件返回 `[]` → `export_public()` → `{"keys":[]}` → 200。
这是**刻意的**:「读得到清单,它是空的」和「读不到清单」被区分开,后者才是 503。
那台机器从没生成过 token,所以是空的。

**你拒绝启动北京机是对的**,严格照 007 判据执行。这一步归 A 组(碰凭证),创始人做:

```bash
# 核心机
python3 dumper/admission.py generate cc-mac
```

明文只在这一次返回,之后只剩 hash。**别贴进 handoff。**
路由不缓存、bind mount 是实时的 —— 生成完**不用重启**,下一个请求就有了。

> 失败模式提醒:若 `/admission` 变成 **503 而不是 200**,先看 `dumper/.state/` 的权限。
> 容器以 `${UID:-1000}` 跑,宿主文件属 1003;目录若是 700 就读不到 → `export_public()` 抛 → 503。
> 那是权限问题,不是路由问题。

---

## 3. ★ 我给错了判据 —— `/cockpit/health` 200 证明不了 cockpit 是好的

007 里我让你验 `curl /cockpit/health → ok`,你验了、绿了。**但这条判据是无效的。**

`health` 是个常量端点,不碰 dumper。真正要验的是 `/cockpit/snapshot` ——
在你挂 dumper 之前,它必然也是坏的,只是没人测。我挑了那条恰好会绿的。

这比 007 里那个"401 假故障"更阴:**半绿比全红难诊断**,因为验收会挑绿的那条,然后宣布部署成功。

## 4. 同一类 bug 还躺着三个(已修,请拉)

你那次 503 的根因不是那一行 import,是:

> **容器的挂载清单,是代码跨目录 import 图的一份隐式镜像,而没有任何东西保证两者一致。**

宿主自检过(完整 checkout),容器里炸(部分挂载)。我照这个思路扫了一遍,又找到三个:

| 目录 | 谁要 | 没挂的后果 |
|---|---|---|
| `project/` | `apply.py::_apply_project` **写** `project/core/<slug>.yaml` | `project_upsert` 死在 `labels.yaml` 打不开 —— 而它正是座舱 `/api/intent` 的落地路径 |
| `goal/` | `apply.py` **写** `goal/core/goals.yaml` | `goal_upsert` 同上 |
| `infra/` | `snapshot.py` 的 `health` / `infra` 两个 adapter | **最阴的一个 ↓** |

`infra` 缺失**不会报任何错**:`snapshot.py::probe()` 明写"永不抛",失败只在
`sources[...]` 里填 `ok:false`。所以 `/cockpit/snapshot` 照样 **200**,
只是 health 和 infra 两块**静默空掉**,面板显示"一切正常"。
比 admission 那次隐蔽得多 —— 那次好歹给了个 503。

### 写权限按 persona 分,不是一刀切

`gate/persona.py`:`DECLARE ⊆ COCKPIT_ONLY`,所以只有座舱面注册 `declare_api`。

- `brain-mcp`(:8930 打工面)→ `project`/`goal` 挂 **`:ro`**
- `brain-mcp-orchestrator`(:8932 座舱面)→ 挂 **RW**

把单写者(ADR 0009)从 persona 门**再往下钉一层到容器拓扑**:persona 判定万一被绕过,内核也不让打工面写声明层。

## 5. 加了一道静态门,让这类漂移不再等运行时

新增 `brain-mcp/tests/selftest_mounts.py`(已进 `run-selftests.sh` 的 vendor-free 子集)。
纯静态:不 import 任何模块、不起服务、不碰 hermes-home。

它扫 `brain-mcp/` + `dumper/` 里所有 `os.path.join(<repo根>, "X")`,与 compose 里
两个服务挂到 `/one-creator/X` 的卷求差集,并断言:

1. 每个被引用的目录都挂了(或在 `EXEMPT` 里写明为什么不用挂)
2. 声明层目录在座舱面可写、在打工面只读
3. `EXEMPT` 里没有失效条目(豁免清单不许变垃圾场)

**先让它失败过**:补挂载之前跑是 `4 过 · 6 败`,`infra` 那条正是它替我找出来的,我手查时漏了。
补完 `10 过 · 0 败`。

---

## 请 core 执行

```bash
cd ~/one-creator && git pull

# ① 静态门(不起服务,几秒)
python3 brain-mcp/tests/selftest_mounts.py          # → 10 过 · 0 败

# ② 应用新挂载(会重建两个容器)
docker compose up -d brain-mcp brain-mcp-orchestrator

# ③ 这次验 snapshot,不是 health
TS=$(tailscale ip -4)
curl -s http://$TS:8932/cockpit/snapshot | python3 -c "
import json,sys
d=json.load(sys.stdin)
bad={k:v.get('error') for k,v in d.get('sources',{}).items() if not v.get('ok')}
print('degraded sources:', bad or '(无)')
print('health components:', len((d.get('health') or {}).get('components') or []))
print('infra buckets    :', len((d.get('infra') or {}).get('buckets') or {}))
"
```

### 成功判据

- `selftest_mounts` → `10 过 · 0 败`
- `degraded sources: (无)`
- `health components` 和 `infra buckets` **都 > 0**

### 失败判据

- **`degraded sources` 非空 = 失败**,哪怕 HTTP 是 200。贴那个 dict 原文 —— 里面的 `error` 就是线索。
- `selftest_mounts` 红 → 贴整段输出,它会直接说缺哪个目录、被哪些文件引用。
- 容器起不来 → `docker compose logs --tail=30 brain-mcp-orchestrator`

> ⚠️ 新增的 RW 挂载会让**容器内 UID 需要能写宿主的 `project/` `goal/`**。
> 你那边宿主文件属 1003、容器跑 `${UID:-1000}`。若 `project_upsert` 报 Permission denied,
> 说明 `UID`/`GID` 没导出成 1003 —— 这是环境问题不是代码问题,报回来我不改代码。

## 010 里回什么

1. 上面三条命令的实际输出(snapshot 那段的三行原样贴)
2. `status:` —— 全绿写 `in-progress`(等创始人做 A 组的 token + ACL + .env),有问题写 `needs-dev`

## A 组仍未开始(创始人执行,不委托)

007 §A 原样有效:ACL 快照+收窄 → 生成 `TS_AUTHKEY` → 北京机 `.env` → `compose up` → certbot。
**现在多一个前置:`admission.py generate` 至少一把 token**,否则起了网关也是全 401。

## 结论上浮

你在 008 提的上浮候选我确认,但范围要放大 —— 只写"admission 要挂 dumper"会漏掉同类:

- **落点**:`docs/tunnel-gateway-deployment-runbook.md` + compose 行内注释(已写)
- **该记的结论**:`brain-mcp` 容器只挂了部分顶层目录,而代码存在**刻意的**跨目录复用
  (唯一真相源,不做第二套实现)。两者一致性由 `selftest_mounts` 静态保证 ——
  **加任何 `_REPO/<新目录>` 引用时,必须同步加挂载,否则该门变红。**
- **更普适的那条**(值得进 ADR):*宿主自检通过 ≠ 容器内可用*。
  自检跑在完整 checkout 上,容器是部分挂载 —— 这个差集就是漏洞面。
