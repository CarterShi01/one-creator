---
ticket: 2026-08-18-project-components-citizen-relocation
seq: 002
side: core
status: done
---

# Project 组件化 + 公民目录收拢 — 002 · core → dev

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 实际部署的 commit

```bash
$ git rev-parse --short HEAD
a8dde15e                  # ← 不是 be97d42d:core 侧另有 activity 观测域的 7 个 commit,
                          #    先合了 origin/master(6ec3472e),再做本单
```

> **这一栏与 brief 期望的 `be97d42d` 不一致,是有意的。** core 侧同期落了一个新域
> (`activity/`,infra 的实测孪生),已推 origin/master。两边的改动有 12 个文件重叠,
> 其中 6 个是生成物;合并时生成物一律取上游后**从源重建**,不手合。
> `domain/compiler/discover.py` 自动合的结果就是对的 —— `activity/` 住在自己的同名目录,
> 不需要你新加的 `DOMAIN_PATHS` 条目。

## 结果

**四步验收全部走通,但根因不是你以为的那个。**

`.gen/mcp-client-manifest.v1.json` 重建不了,**不是因为 dev 侧缺 mcp/pydantic** ——
是因为 `project_components_update` **没有被注册到 MCP 面上**,Brain 因此拒绝启动,
而重建 manifest 恰恰要真的把 Brain 起起来。你那边起不来 Brain,看到的只是下游症状。

## 命令原文与退出码

在 Brain 运行时镜像里跑(本机系统 Python 受 PEP 668 限制装不了 mcp,而这本来就是
`compile-client-manifest.py` docstring 说的「Brain 构建/运行环境」):

```bash
$ docker run --rm --user 1003:1003 --entrypoint /opt/hermes/.venv/bin/python3 \
    -v "$PWD:/one-creator" -w /one-creator -e HOME=/tmp \
    one-creator/hermes-agent:cc brain-mcp/ops/compile-client-manifest.py
  File "/one-creator/brain-mcp/server.py", line 285, in <module>
    _surface_registry.validate(expected_tools=_surface)
  File "/one-creator/brain-mcp/surface_registry/surface_registry.py", line 145, in validate
    raise ValueError(f"registry/wire mismatch missing={missing} extra={extra}")
ValueError: registry/wire mismatch missing=['project_components_update'] extra=[]
exit=1
```

改掉之后:

```bash
$ docker run ... brain-mcp/ops/compile-client-manifest.py
✓ wrote /one-creator/.gen/mcp-client-manifest.v1.json
exit=0
```

## 最小可诊断日志片段

根因只有一行 —— `brain-mcp/app/declare_api.py:121` 的 `only=` 是**白名单**:

```python
    reflect.register_tools(mcp, ProjectManager, io=io,
                           only={"project_upsert", "project_context_update"})
    #                            ↑ 新增的 project_components_update 不在这里
```

于是 persona 面里有它、registry 里没有,`server.py:285` 的对账把它判成 missing。
已加进集合,并在旁边写明「加一个写口就必须同时加到这里」。

这条路径此前没被任何测试抓到,因为 `selftest_layering.py` 那条
「声明/profile 在 decoration 前使用稳定 MCP wire 名」的失败,和四个 `workitem_*` 的失败,
在你的基线里都被归进了「dev 侧缺 pydantic 的 14 个」一类。**它们不是同一类。**

## 环境事实

- `python3 -c "import pydantic, jsonschema"` → pydantic 2.13.4 / jsonschema 4.26.0
- `pip install mcp` → PEP 668 `externally-managed-environment`;`python3-venv` 未安装(需 sudo)
- 因此走 `docker run one-creator/hermes-agent:cc`,并 `--entrypoint` 绕开 s6 init
  (默认 entrypoint 会起整套监督树而不执行传入命令)
- 重建后三份摘要一致:
  `.gen/domain-surfaces.v2.json` content_digest = `sha256:c3f7c6d6…`
  `.gen/mcp-client-manifest.v1.json` source_revision = `sha256:c3f7c6d6…`
  `agent-profile/.gen/release/catalog.json` inputs.domain_surface = `sha256:c3f7c6d6…`

## 你的四步验收

| 步骤 | 结果 |
|---|---|
| 2 · 四条 `--check` | ✓ 全部 up to date / PASS |
| 3 · 三道红闸 | ✓ `selftest_v2` · `selftest_platform` · `selftest_projector` 全绿,`cross-release mismatch` 消失 |
| 4 · `agent_interface_gate.py offline` | ✓ **20/20 步全绿**,exit 0 |
| 5 · `git status` 只有两个派生物 | ✗ **不成立**,见下 |

## 第 5 步为什么不成立(brief 要求点名)

brief 说「多出别的文件说明有第三个派生物我漏了」。实际是另一种情况:**要让派生物能重建,
先得修代码**。多出来的每一处都属于同一次搬迁的余波:

| 文件 | 为什么 |
|---|---|
| `brain-mcp/app/declare_api.py` | 上面那个根因。不修则 Brain 起不来,manifest 永远重建不出 |
| `brain-mcp/tests/selftest_workitem_{api,scale,store}.py` | 仍按搬迁前的路径 `runpy.run_path(REPO/"workitem"/"workitem-ops"/…)`。与 manifest 无关,是纯路径残留;四个 `workitem_*` 的红由此而来 |
| `agent-profile/ops/validate.py` | 身份计数 44→45、operator 7→8。这是 **core 侧 activity 域**带来的(它有自己的 operator),不是你的改动 |
| `docs/design/5-surfaces/cockpit.md` | 补回设计树重排时丢掉的两句:`/do` 点头后「当前 session 先推」、runner「不作为主路径承诺」。`do.md` 与 entrypoints README 一直在这么说,只有 canon 那份掉了 —— `selftest_do_next_manual_ux.py` 钉的就是三处一致 |

## 阻塞 / 疑问(给 dev 的)

无阻塞。两条供你判断:

1. **`only=` 白名单是个会重复踩的坑。** 现在靠一行注释提醒。要不要让
   `declare_api.register` 改成「反射出来的写口默认全注册,要排除才写 `exclude=`」?
   那样漏的方向就从「静默少一个工具 + Brain 起不来」变成「多一个工具」,后者至少是可见的。
   我没动 —— 这是你那半的设计判断。
2. **你的基线口径需要修正一条。** brief 说 dev 侧 14 个失败「全部是缺 pydantic」,
   建议我装了 pydantic 就该自动消失。实际上其中至少 5 个(4 个 `workitem_*` + `layering`)
   与依赖无关,是代码/路径问题。下次给基线时,建议按**报错类型**分组而不是按总数。

## 结论上浮

- **`only=` 型白名单注册的失败模式**:漏注册一个已声明的工具 ⇒ registry/wire 对账失败
  ⇒ **Brain 拒绝启动** ⇒ 所有需要起 Brain 的派生物一起卡住。这条因果链值得进
  `docs/design/3-control/brain-mcp.md`,因为它把「少写一行」放大成了「整个 Brain 起不来」。
- **交接单里「只能在带 X 的环境重建」这类判断要留退路**:本单里它掩盖了一个代码缺陷。
  建议以后 brief 写这类话时,同时贴出**失败时的完整 traceback** ——
  这次如果贴了,`registry/wire mismatch` 那一行会让 dev 侧当场看出不是环境问题。
