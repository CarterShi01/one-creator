---
ticket: 2026-08-11-infra-ontology
seq: 033
side: dev
---

# infra ontology 化 + 座舱跟进 — 033 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 这次要 core 干什么(一句话)

**dev 机上跑不了的验证,全在这里。** 本机没有 `pip` / `jsonschema` / `docker` /
`node_modules` —— 于是 schema 校验、全景生成、真体检、TS 编译、e2e 视觉基线
**一样都没跑过**。代码逻辑本身有 82 项 selftest 兜着(全绿),但上面那五类
**只有 core 能验**。

另外有 **4 个判断题**只有创始人/核心机答得了(§5),它们不答,两条断言就只能一直
停在 `severity: warn`。

## 基于哪个 commit

```
one-creator@master     已 rebase 到 998db115 之后并**直接推上 master**(创始人 2026-08-11 决定)
```

> ⚠️ **本单写就时原计划是"停在分支等 review"**,创始人当场改为直推 master。
> rebase 过程中撞上上游 31 个 commit,三处需要 core 知道的集成结果见 §0。

rebase 后的十二个 commit(sha 已变,按顺序):

```
2034c5e4 fix(infra)   components.yaml 六个缺口 + 一条烧了 6 天的假红
8c3566f8 docs(infra)  Palantir 调研 + design/infra-ontology.md + ADR 0114
98a7c18e feat(infra)  edges() 关系投影 —— 六种边全部派生            [1/4]
e2aa5b25 feat(infra)  Expectation 公民 —— 一个节点能挂多条检查       [2/4]
947122a6 feat(infra)  Procedure 公民 —— produces − 现状 = 差什么     [3/4]
07a57601 feat(infra)  infra_query —— 这个域唯一的 agent 面           [4/4]
ced2b817 fix(infra)   infra_query 抛 CitizenError(基座闸⑩抓到的)
885274e8 fix(infra)   infra_view 与 doctor 走同一个断言入口
fa3bfaf3 feat(cockpit) 契约链:expectations[] / impacted_capabilities / findings
bb0006cf feat(cockpit) 基建面板:判据升级 · 波及面排序 · 第四镜头 · 声明带
```

> 已在 master 上。core 直接 `git pull --ff-only` 即可。

---

## 0. rebase 到 master 时的三处集成结果(core 需要知道)

推之前 rebase 到 `998db115`(上游 31 个 commit,主要是 ADR 0113 的 storage custody),
撞出三处,都已解并跑绿,但 core 应当知道:

| # | 撞了什么 | 怎么解的 |
|---|---|---|
| 1 | `components.yaml`:上游把 `hermes-webui` 的 surface 改成 `chat`、删了 `hermes-kanban`,同时**保留**着 `brain-mcp` | 取上游的 `hermes-webui`,**保留我删 `brain-mcp` 的墓碑**,不复活 `hermes-kanban` |
| 2 | 我的声明断言 `kanban-db-present` 指向的 `infra://kanban-db` **被上游删了**(storage custody 接管) | **直接删掉那条断言** —— 断言指向不存在的对象就是探针打空,正是本轮删 `brain-mcp` 假红时立的规矩。新的 storage 组件该不该有断言,由 storage 线自己判 |
| 3 | **ADR 编号撞车**:上游也用了 `0112`(hermes-kanban-retired) | 我的改成 **`ADR-0114`**,全部引用同步 |

另有一处**判据被上游数据推翻后改硬**:`selftest_edges` 原来断言"活数据里六种边都在",
而上游删掉 `hermes-kanban`/`kanban-db` 后 `depends_on` 与 `checked_via` 在真声明里**归零** ——
派生逻辑一行没坏,是判据写错了对象。改成**在合成 fixture 上验派生**,
另对活数据只断言结构性的三种。**断言"数据长什么样"是脆的,要断言的是"派生认不认得这种边"。**

## 1. 请 core 执行 —— 声明层(必须先跑,后面都依赖它)

```bash
cd <repo> && git fetch origin && git checkout infra-ontology-phase1 && git pull --ff-only

# ① schema 校验 —— dev 机无 jsonschema,这一步从未跑过
python3 -c "import jsonschema" || pip install jsonschema
python3 infra/infra-ops/validate.py ; echo "rc=$?"

# ② 全景表重生成 —— infra/README.md 的 SYSTEM-VIEW 块仍是旧的 36 条视图
python3 infra/infra-ops/gen-system-view.py
git diff --stat infra/README.md

# ③ 派生 manifest 的 diff 闸
python3 domain/ops/gen-citizen-manifest.py infra --check

# ④ 四个新 selftest(dev 上全绿,core 复跑一遍)
for f in edges expectations procedures infra_query; do
  python3 "infra/infra-ops/selftest_$f.py" | tail -1
done
python3 domain/ops/selftest_domain_kernel.py | tail -1
```

**怎么算成功**

- ① `rc=0` 且无输出。**新增两张表**(`expectations.yaml` / `procedures.yaml`)
  是第一次过 schema —— 它们的 `.schema.json` 也是新写的,这一步是它们唯一的实证。
- ② `infra/README.md` 的 diff 里应看到 **40 条**(上游的 storage 两条 + 我补的六条 − `brain-mcp`/`hermes-kanban`),且新增
  `brain-mcp-cockpit-bot` / `bridge-socat-{browser,win,cu}` / `hermes-studio` / `n8n`,
  消失 `brain-mcp`。**生成物请一并 commit。**
- ③ `✓ infra/domain.yaml 与类一致`
- ④ 依次 `19 过 0 败` / `20 过 0 败` / `15 过 0 败` / `28 过 0 败` / `49 过 0 败`

**失败时额外贴**:①的完整 stderr(schema 报错会指到具体是哪张表哪一行)。

---

## 2. 请 core 执行 —— 真体检(这是本轮最重要的验证)

```bash
# ⑤ 真跑一次体检(--no-alert:先别推 lark)
python3 infra/infra-ops/doctor.py --no-alert

# ⑥ CLI 产能视图(会逐条打印多断言对象)
python3 infra/infra-ops/infra_view.py | head -60

# ⑦ 落盘结构:新增的 expectations 明细键
python3 -c "
import json;d=json.load(open('infra/.state/health.json'))['results']
print('节点数:', len(d))
print('带 expectations 键的:', sum(1 for v in d.values() if 'expectations' in v))
import itertools
for k,v in itertools.islice(((k,v) for k,v in d.items() if len(v.get('expectations',[]))>1),3):
    print(k, '→', [(e['name'],e['state'],e['severity']) for e in v['expectations']])
"
```

**怎么算成功**(逐条核,这些是本轮改动的兑现点)

| # | 应当看到 | 为什么它重要 |
|---|---|---|
| a | **`brain-mcp` 这一行消失** | 它随 ADR 0091 于 08-05 退役,而声明还在且 `critical: true`;`check_container` 是精确 token 匹配 ⇒ **它每天红一次并告警,已经烧了 6 天** |
| b | `brain-mcp-cockpit-bot` / 三条 `bridge-socat-*` 出现且**为绿** | 它们一直在跑但从没进过清单 |
| c | `cli-proxy-api` 打印 **`2 条断言`** 并缩进两行 | 旧模型一个节点只能有一条 check |
| d | `hermes-studio` / `n8n` 显示 `只声明(不检)` | 它们带 `profiles:`,`up.sh` 不起 ⇒ 写 `container:` 探针就是造新假红 |
| e | ⑦ 里 `带 expectations 键的` == 节点数 | 座舱靠它显示"哪一条红了" |
| f | 红行尾出现 `⇢ 失能 <能力名>` | `backed_by` 边第一次可见 |

**失败时额外贴**:`docker ps --format '{{.Names}}'` 全量 + ⑤ 的完整输出。

---

## 3. 请 core 执行 —— 座舱(dev 机没有 node_modules,TS 一行没编译过)

```bash
# ⑧ 类型检查 —— 三处契约改动只经人工核对
(cd cockpit/panel && npm ci && npx tsc --noEmit) ; echo "panel rc=$?"
(cd cockpit/web   && npm ci && npx tsc --noEmit) ; echo "web   rc=$?"

# ⑨ brain 侧 adapter 自测(契约测试盯着 infra_view 的返回形状)
python3 brain-mcp/app/snapshot.py --selftest

# ⑩ e2e 视觉基线 —— 基建面板 UI 变了,旧基线必然全红
(cd cockpit/web && npx playwright test visual.spec.ts --update-snapshots)
git status --short cockpit/web/e2e/visual.spec.ts-snapshots/
```

**怎么算成功**

- ⑧ 两个 `rc=0`。**最可能出错的三处**,若报错请直接贴:
  - `cockpit/contract/scoping.ts` —— `Record<keyof CockpitSnapshot, …>` 是**穷举**的,
    我给 `infraFindings` 补了规则;漏了会报 missing property
  - `cockpit/web/src/fixture.ts` —— ~50 条 `InfraCapability` 字面量,
    我把两个新字段在 `InfraFixtureGroup` 里放成可省 + `fixtureInfra` 补缺省
  - `cockpit/web/src/components/infra/InfraView.tsx` —— 新增两个组件
    (`FindingsBand` / `BackingTable`),`HEALTH_RANK` 改从 `model.ts` 导入
- ⑨ 无 assertion 失败。它会验"读盘模式下不许探测"——这条纪律我没动,但
  `infra_view` 的内部改了,值得确认没把探测带回请求路径。
- ⑩ 应重生成 **8 张既有 infra 基线** + **1 张新的 `infra-backing`**
  (第四镜头「能用什么」的新用例)。**基线图请一并 commit。**

**人工看一眼**(截图或描述即可,这几处是给人用的,自动化验不了):

1. 基建域顶部是否多了一条**「声明对不上 N」**的折叠带(默认收起);
2. 镜头栏是否多了 **「能用什么」** 一档,点开是三列表(能力 / 后端 / 后端状态);
3. 异常带的行尾是否出现 **「失能 N」**;
4. 点开任一对象的抽屉,是否多了 **「谁在看着它」**(逐条断言)与
   **「谁靠着它」**(仅当有能力靠它时出现)两节。

---

## 4. 已知风险 / 不可逆动作

- **无不可逆动作。** 本轮全部只读:`mutations` 仍恒为空(ADR 0104 未重开),
  `doctor` 只报告不自动修。
- **唯一的删除**是 `components.yaml` 里 `brain-mcp` 那一条声明 ——
  它对应的服务早在 08-05 就不存在了(`docker-compose.yml` 里有退役说明)。
  若 core 上**居然还有** `oc-brain-mcp` 容器在跑,**请立刻停下并回报**,
  那意味着退役没做干净,删声明会让一个在跑的东西失去监控。
- ⑩ 的 `--update-snapshots` 会覆盖既有基线。**先确认 ⑧ 通过再跑** ——
  编译不过时截出来的图会把错误状态固化成"正确基线"。

---

## 5. 需要创始人/core 判断的四件事(不答就只能一直挂着)

这四条 dev 机上答不了,它们的答案会直接改声明。

### ① 两条新断言现在是 `severity: warn`,能不能升 `critical`?

`infra/core/expectations.yaml` 里现在只剩**一条**(另一条随 `kanban-db` 一起删了,见 §0),它因为**探针没在真机上实证过**而先给了 warn
(本轮刚删掉一条烧了 6 天的假红,不想立刻造第二条):

| 断言 | 探针 | 要确认的 |
|---|---|---|
| `cli-proxy-api-serving` | `port:127.0.0.1:8317` | 容器起着时这个端口真的可连吗?(它证明的是"在服务",而 `container:` 只证明"容器在") |

**⑤ 跑完看这条是不是绿。绿 → 请把 `severity` 改成 `critical` 并 commit;
红 → 贴出来,探针写错了我改。**

### ② `notebook` 的 `declared_in` 指到 `notebook`,而它既不存在也没被 gitignore

`graph_findings()` 报的第一条。它是独立 git repo 挂载进来的?那该 gitignore;
还是路径写错了?**二选一,请告诉我。**

### ③ `dify-canary` / `idea-factory-top3` 是 `transport: http` 但落不到任何 infra 对象

它们的 endpoint 是 `http://172.18.0.1:2280` 和 `:8100`(docker 网关 IP)。
判据是:**`transport: http` = 常驻端点 = 必然有一个 infra 对象**。
现在这两条能力的后端在 infra 里不存在 ⇒ 它们挂了没人知道。

**请确认它们各自对应哪个组件**(l3-host 上的 Dify?北京机?一个未声明的 socat 转发?),
我据此补 `components.yaml` 或补一条端口映射规则。

### ④ `hermes-cron-run-records` 的 `declared_in` 装了两条路径

```
brain-mcp/offline/housekeeping/housekeeping_tick.py + hermes-home/cron/jobs.json
```

一个字段装了两条 `declared_by` 边 —— 字段语义被撑破。**拆成两条?还是以哪一条为准?**

---

## 6. 背景(要不要读随你)

- 设计:[`docs/design/infra-ontology.md`](../../design/infra-ontology.md) —— 目标状态,
  含**被否决的中途方案**(切九类实体 / 建 `edges.yaml`,都废了,§8 记着为什么)
- 决策:[ADR-0114](../../adr/0114-reflection-mode-per-domain.md) —— 反射模式按域选
- 调研:[`docs/research/palantir-ontology-and-oc-citizen-model.md`](../../research/palantir-ontology-and-oc-citizen-model.md)

一句话概括这轮做了什么:**不是给 infra 更多的类型,是给它一张断言表、一张规程表,
和一个从既有字段算出来的边投影**。三张节点表(`machines`/`hands`/`components`)
除了那六个缺口修正之外,**一个字节没动**;`domain/` 基座**零改动**。
