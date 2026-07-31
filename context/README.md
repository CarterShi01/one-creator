# `context/` —— 上下文平面(声明层)

> **一句话**:OC 自我定义为「超级个体的上下文操作系统」,本模块就是**上下文这件事本身的户口**。
>
> 权威设计 = [`docs/design/context-plane.md`](../docs/design/context-plane.md)(canon: `context`);
> 决策增量 = [ADR 0080](../docs/adr/0080-context-plane-first-class-carriers-registry.md);
> 怎么落 = [`docs/briefs/context-plane-spec-and-implementation-plan.md`](../docs/briefs/context-plane-spec-and-implementation-plan.md)。

## 先记住两句

1. **Context 是横切面(plane),不是第六域(海拔)。** 五域(Goal/Project/WorkItem/Team/Infra)回答
   「工作怎么分配」;本模块回答「每一层的上下文用什么承载、按什么规矩流动」。二者正交。
   **不新增第六域,不新增 Cockpit 第六频道。**
2. **本目录一份实例文档都不装。** 只装声明(该长什么样)。实例住各项目 `docs/**` 与
   `hermes-home/memories/`;运行态住 `brain-mcp/`。三层分离见 ADR 0069。

## 目录

| 路径 | 干什么 |
|---|---|
| `core/carriers.yaml` | ★ **承载注册表** —— 承载的出生控制 + `context_read` 合法 scheme 的单一真相源 |
| `core/carriers.schema.json` | 上表的形检(闭集枚举 + `additionalProperties:false`) |
| `core/genres.yaml` · `core/*.schema.json` | records 承载的文种注册表与 frontmatter schema；工作面以 `workitem_ref` 为键 |
| `materialize/` | 分发与生成:`templates/{knowledge,work}/` · `install/install-context.sh` · `ci/adr-validate.yml` · `compile/gen-contracts.py` |
| `.gen/context-protocol.v1.json` | 给 oc-cockpit 消费的**生成契约**(构造式白名单 + `contractSha256`);不手编 |
| `context-ops/` | 验收/物化:`validate-adr.py` · `gen-{adr,design,work}-index.py` · `create-workitem-context.py` · selftests |
| `reference/` | 上游 miner(spec-kit / bmad 镜像 + `sources.yaml` + `sync-source.sh`) |
| `api.py` | **唯一读门**(声明侧):`carriers()` · `read_schemes()` · `carrier_for_scheme()` · `planned_carriers()` · `validation_errors()` |

> **迁移已完成(C2)**:`records` 承载的标准件已从 `idp-standards/records/` 搬入
> `core/` · `materialize/` · `context-ops/` · `reference/`。**项目侧 runtime 路径与文件名一字未改**
> (`<proj>/docs/adr/scripts/validate-adr.py` 等),已装项目零改动继续绿。

## 承载(carrier)

承载 = 一种上下文的物理住法。**承载不持真相,只声明指回哪**,也不回写五域。

| carrier | 方向 | 住哪 | scheme | 状态 |
|---|---|---|---|---|
| `records` | sideways 给同期其他手 | 各项目 `docs/**` | `repo://` | ✅ |
| `artifact` | sideways | WorkItem `artifact-index.yaml` + 外部引用 | `artifact://` | ✅ |
| `memory` | downward 给未来编译 | `hermes-home/memories/` | `memory://` | ✅ |
| `runlog` | downward | (拟)`memories/runlogs/` | `runlog://` | 🚧 **planned** |
| `semantic` | inward 系统自描述 | `brain-mcp/projection/semantic/` | — | ✅ |

`status: planned` 是**一等状态**:让「已声明未实现」进机检,而不是躺在 `docs/TODO.md` 里。

## 自检

```bash
python context/context-ops/validate_carriers.py --selftest   # 每条规则的红绿例 + 契约断言
python context/context-ops/validate_carriers.py              # 校验真实注册表
python context/materialize/compile/gen-contracts.py --check  # .gen 契约是否已同步
```

## 加一种承载的正确姿势

1. 先问**方向**(upward / downward / sideways / inward)——答不出就说明还没想清楚它给谁用;
2. 往 `core/carriers.yaml` 加一条(新字段/新取值 → **先改 schema**,出生控制);
3. 实现读法后再把 `status` 从 `planned` 翻成 `implemented`;
4. 运行侧从 `api.read_schemes()` 取白名单 —— **不要**在 `context_reader.py` 里加 `elif`;
5. 重跑 `gen-contracts.py` 刷 `.gen` 契约并提交(CI 守 `--check`)。
