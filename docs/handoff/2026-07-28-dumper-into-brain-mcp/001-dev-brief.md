---
ticket: 2026-07-28-dumper-into-brain-mcp
seq: 001
side: dev            # dev = Windows 开发机
---

# dumper/ 并入 brain-mcp — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 30 秒版

仓库根的 `dumper/` **已整体并入 `brain-mcp/`,目录已不存在**。按职责重命名:

| 原 | 新 | 它是什么 |
|---|---|---|
| `dumper/whitelist.py` | `brain-mcp/gate/egress.py` | 出境边界:构造式减法 |
| `dumper/intents.py` | `brain-mcp/gate/ingress.py` | 入境边界:外部提案校验 |
| `dumper/admission.py` | `brain-mcp/gate/admission.py` | 准入边界:谁能进门 |
| `dumper/apply.py` | `brain-mcp/intent/control/appliers.py` | 声明层落盘 |
| `dumper/snapshot.py` + `adapters/` | `brain-mcp/projection/` | 人面全景读模型 |
| `dumper/focus.yaml` | `goal/core/focus.yaml` | 创始人手写的声明 |
| `dumper/dump.py` | 已删,CLI 并进 `projection/snapshot.py` | |

**纯搬迁 + 改名,业务逻辑一行没动。**

## 基于哪个 commit

```
one-creator@c820671   本次迁移
```

`git pull --ff-only` 后 `git log --oneline -1` 应看到 `c820671`。

## 🔴 第 1 步必须手动,而且在重启之前 —— 否则所有手会 401

`dumper/.state/admission_keys.json` 是**公网准入的活清单**,它 gitignored,
**`git pull` 不会帮你搬**。而 `admission.py` 的清单路径是
`os.path.join(_HERE, ".state", ...)` —— 跟着模块走。

模块搬了、文件没搬 ⇒ `export_public()` 返回空列表 ⇒ `GET /admission` 依然 **200**
⇒ **每一只手都拿 401**。

> 这是最坏的一种失败:**不报错,只是谁都进不来**。而 401 会让人去查自己的 token,
> 查错方向。

```bash
cd ~/one-creator

# ① 先看旧清单还在不在(pull 之前做,pull 之后 dumper/ 目录会消失但 .state 因
#    gitignored 会留下)
ls -la dumper/.state/ 2>/dev/null

git pull --ff-only

# ② 手动搬清单 —— 这一步不能省
mkdir -p brain-mcp/gate/.state
mv dumper/.state/admission_keys.json brain-mcp/gate/.state/
# applied.json 不用搬(死数据:load_state 只在已退役的 bus 流程里用)
rm -rf dumper          # 只剩空壳/pycache 了

# ③ 立刻验证清单读得到(**这一步过不了就别往下走**)
python3 -c "
import sys, os
sys.path.insert(0, 'brain-mcp')
import _paths, admission
d = admission.export_public()
print('keys 数:', len(d['keys']))
print('清单路径:', admission.DEFAULT_PATH)
raise SystemExit(0 if d['keys'] else 1)
"
echo "rc=$?   # 必须是 0;keys 数应与迁移前一致"
```

## 第 2 步:自检(全部应 rc=0)

```bash
python3 brain-mcp/projection/snapshot.py --selftest        ; echo "snapshot rc=$?"
python3 brain-mcp/intent/control/appliers.py --selftest    ; echo "appliers rc=$?"
python3 brain-mcp/gate/ingress.py --selftest               ; echo "ingress  rc=$?"
python3 brain-mcp/gate/admission.py --selftest             ; echo "admission rc=$?"
python3 brain-mcp/intent/control/declare_api.py --selftest ; echo "declare  rc=$?"
python3 brain-mcp/serve/cockpit_routes.py                  ; echo "routes   rc=$?"
python3 brain-mcp/tests/selftest_mounts.py                 ; echo "mounts   rc=$?"
python3 brain-mcp/tests/selftest_layering.py               ; echo "layering rc=$?"
python3 infra/ops/doctor.py --selftest                     ; echo "doctor   rc=$?"
bash brain-mcp/run-selftests.sh                            ; echo "全套     rc=$?"
```

> `run-selftests.sh` 在开发机跑不全(无 hermes_cli),**核心机这一条最有价值**。

## 第 3 步:重建容器(★ 需创始人点头,会短暂中断)

**挂载变了**(两个服务各删了一行 `./dumper:ro`),所以是 `up -d` 重建,不是 restart:

```bash
docker compose up -d brain-mcp brain-mcp-orchestrator
docker compose ps | grep brain-mcp
```

## 第 4 步:验证

```bash
# 4a. 准入清单非空 —— 【200 但 keys 为空】算失败,不算成功
curl -s http://127.0.0.1:8932/admission | python3 -c "
import sys, json
d = json.load(sys.stdin)
print('keys 数:', len(d.get('keys') or []))
raise SystemExit(0 if d.get('keys') else 1)"
echo "rc=$?"

# 4b. 拿真 token 实调一次公网手面,不能是 401
#     (在能上公网的机器上:curl -H 'Authorization: Bearer <token>' https://mcp.enjoyapier.cloud/mcp)

# 4c. 快照仍完整
curl -s http://127.0.0.1:8932/cockpit/snapshot | python3 -c "
import sys, json
s = json.load(sys.stdin)
for k, v in sorted(s['sources'].items()):
    print(f\"{k:10} ok={v['ok']}  {(v['error'] or '')[:50]}\")
print('源数:', len(s['sources']))"

# 4d. 缓存恒 miss + 构建耗时
curl -s -D- -o /dev/null http://127.0.0.1:8932/cockpit/snapshot | grep -i x-oc-cache
for i in 1 2 3 4 5; do
  curl -s -o /dev/null -w '%{time_total}\n' 'http://127.0.0.1:8932/cockpit/snapshot?refresh=1'
done

# 4e. 写通道通(声明层真的落盘)—— 手调一次 project_upsert 或 goal_upsert
```

## 怎么算成功

- 第 1 步 ③ 的 `rc=0` 且 keys 数与迁移前一致
- 十项自检全 rc=0,`run-selftests.sh` 全套通过
- 两个容器 Up
- `GET /admission` 的 keys **非空**;真 token 实调**不是 401**
- 快照源数与迁移前一致、各源 ok
- `X-OC-Cache` 恒 `miss`,构建中位数 < 1s
- 写通道通

## 怎么算失败(以及失败时请额外贴什么)

- **`GET /admission` 返回 `{"keys":[]}`** → 第 1 步没做或做错。
  贴 `ls -la brain-mcp/gate/.state/` 与第 1 步 ③ 的完整输出。
- **`ModuleNotFoundError`** → 贴完整栈。多半是某个模块的 `import _paths` 引导没生效。
- **某个源 `ok=false`** → 贴该源 `error` 全文。
- **自检红** → 贴 `✗` 开头的全部行(自带原因)。

## 已知风险 / 不可逆动作

1. 🔴 **第 1 步的手动搬运是本次唯一会"静默炸"的地方**,已在上面单列。
2. 第 3 步重建容器会短暂中断面板 —— 需创始人点头。
3. `rm -rf dumper` 之前请确认 `.state/admission_keys.json` 已搬走。
4. 本次**不涉及 `oc-cockpit`**,公网侧不需要发版。
5. 若要回滚:`git revert c820671` 会把目录搬回去,但**清单文件要手动搬回**
   `dumper/.state/`(同样 gitignored)。

## 背景

规格与完整取舍见
[`docs/briefs/dumper-into-brain-mcp-migration-spec-and-plan.md`](../../briefs/dumper-into-brain-mcp-migration-spec-and-plan.md)。

一句话:**dumper 的名字绑在传输方式上(dump 到 bus),传输一死,名字就成化石。**
新结构按「它做什么」命名;三道边界并排站在 `gate/` 里、看得见 —— 因为看不见的边界,
迟早被绕过。
