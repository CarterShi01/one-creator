---
ticket: 2026-08-18-project-components-citizen-relocation
seq: 001
side: dev
---

# Project 组件化 + 公民目录收拢 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 基于哪个 commit

```
one-creator@be97d42d   已推 origin/master(0203bd74..be97d42d,5 个 commit)
```

五个 commit,从底往上:

| sha | 是什么 |
|---|---|
| `5cb901c8` | 域名不再隐含目录名:`DOMAIN_PATHS` + `domain_dir()` 一处声明落点;顺带堵掉一个静默失败(见 §已知风险 ①) |
| `837154ed` | **Project 新增 `components` 字段**与 `project_components_update` 写口 —— 唯一改了工具面的一条 |
| `474a5762` | `project-intent/` → `project/intent/` |
| `6adb9a2e` | `workitem/` → `project/workitem/` |
| `be97d42d` | 记录 Memory 为什么不搬 |

两次目录搬迁**不动任何 ref / schema / 工具名**,编译产物 diff 只有路径字符串与摘要。
唯一的语义变化来自 `837154ed` 的新工具。

## 为什么要你来跑

有两个派生物只能在带 `jsonschema` + `pydantic` 的环境里重建,dev 侧这台机没有 `pip`,
装不上:

- `.gen/mcp-client-manifest.v1.json` —— `compile-client-manifest.py` 会**真的把 Brain 起起来**
  取 FastMCP 的实际入参 schema(它自己的 docstring 就写明这是有意为之)。`components-update`
  是一个新 operation,所以 manifest 是**内容真的变了**,不是戳记问题,不能手改。
- `architecture/.gen/views/system-model.v1.json` —— `gen_system_model.py` 需要 jsonschema;
  它的声明源 `architecture/core/axes.yaml` 里那句 ops 目录清单被我改过。

在 manifest 重建之前,这三道闸是红的,**全部同一个根因**(`cross-release DomainSurface
mismatch: AgentProfile and Brain were compiled from different Domain releases`):

```
distribution/tests/selftest_v2.py
brain-mcp/tests/selftest_platform.py
brain-mcp/tests/selftest_projector.py
```

对得上就是它:

```
.gen/domain-surfaces.v2.json  content_digest = sha256:4a7b5d8ef8e06177c60e32f665793422d22c8ccf96a8d31476b557cd51fb5fa7
.gen/mcp-client-manifest.v1.json source_revision = sha256:5c895b7ba82f4f327bfd563bc77e37a951c4a5d1e8f8f8268b48c2fd91d4eef2   ← 停在搬迁前
```

## 请 core 执行

```bash
cd <one-creator>
git pull --ff-only
git rev-parse --short HEAD          # 期望 be97d42d

# 1) 重建两个派生物(顺序无关)
python3 brain-mcp/ops/compile-client-manifest.py
python3 architecture/views/gen_system_model.py

# 2) 验证:这四条必须全绿
python3 brain-mcp/ops/compile-client-manifest.py --check
python3 architecture/views/gen_system_model.py --check
python3 domain/compiler/build_surfaces.py --check
python3 agent-profile/ops/compile.py --check

# 3) 之前红的三道闸,现在应该绿
python3 distribution/tests/selftest_v2.py
PYTHONPATH=brain-mcp:brain-mcp/kernel:brain-mcp/app python3 brain-mcp/tests/selftest_platform.py
PYTHONPATH=brain-mcp:brain-mcp/kernel:brain-mcp/app python3 brain-mcp/tests/selftest_projector.py

# 4) 全量闸
python3 tools/verification/agent_interface_gate.py offline

# 5) 把重建结果提上去(只应该有这两个文件 + 可能的 agent-profile 摘要)
git status --porcelain
git add -A && git commit -m "chore(gen): rebuild client manifest and system model on core"
git push origin master
```

## 怎么算成功

- 第 2 步四条全部 `✓ ... is up to date` / `PASS`。
- 第 3 步三条全绿,`cross-release DomainSurface mismatch` 不再出现。
- 第 4 步 `agent_interface_gate.py offline` 走完全部 20 步。
- 第 5 步的 `git status` 里**只有** `.gen/mcp-client-manifest.v1.json` 与
  `architecture/.gen/views/system-model.v1.json`(以及被它们连带的 agent-profile 摘要)。
  多出别的文件说明有第三个派生物我漏了,请在 report 里点名。

## 怎么算失败(以及失败时请额外贴什么)

- **第 1 步起不来 Brain**:贴失败命令 + 退出码 + traceback 末 20 行,并加一句
  `python3 -c "import pydantic, jsonschema; print(pydantic.VERSION, jsonschema.__version__)"` 的输出。
- **第 2 步 `build_surfaces.py --check` 红**:说明重建 manifest 反过来改了别的东西,
  贴 `git diff --stat` + `.gen/domain-surfaces.v2.json` 的 diff 摘要(只要变动行,别贴全文)。
- **第 3 步仍报 cross-release mismatch**:贴上面那两个 digest 的当前值,让我对齐是哪一侧没动。
- **第 4 步有新失败**:先跟下面这份基线对照,**基线内的不用管**。

### dev 侧基线(别去追这些)

我在干净的 `HEAD` 上跑过同一套,`brain-mcp/run-selftests.sh` 有 **14 个失败**,全部是
`ModuleNotFoundError: No module named 'pydantic'` —— 这是 dev 侧缺依赖,不是代码问题。
你那边装了 pydantic,这 14 个应当自动消失;**如果没消失,那才是真问题**。

另外 `project/workitem/workitem-ops/selftest_workitem_docs.py` 有 1 条既有失败
(`FAIL new document needs WorkItem identity`),**搬迁前后一模一样**,与本单无关,别记在这次头上。

## 已知风险 / 不可逆动作

1. **`5cb901c8` 改了漂移闸的严格度。** 原来一个公民的源文件找不到时,`source_digest` 会算成
   空输入的哈希(`sha256:e3b0c442...`),编译照样退出 0,漂移门此后永远绿着盯一个空集合。
   现在 reflect 会硬报错。**如果你那边有任何一个公民目录与 repo 不一致(本地改名、软链、
   残留 `materialize/`),它现在会响亮地失败而不是静默通过** —— 这是有意的,但你可能是第一个撞上的。

2. **每台机、每只手要重跑一次 `distribution apply`。** `release_digest` 变了,
   `distribution/apply/transaction.py:29` 的「摘要相同就跳过」失效,会做一次全量重装。
   写回的文件字节与现在**完全相同**(agent-profile 的 content-addressed blob 只动了
   `project-intent-governance` 那一份),所以是空转,但会重写每只手的 receipt。
   **挑个没有手在跑的时间点。** 不做也不会坏,只是下次装的时候一起做。

3. **`components` 默认全开,所以现有项目的编译结果不变。** 只有显式调
   `project_components_update` 关掉某一样才会变。中心 Object DB 里已有的 project 行没有
   `components` 键 —— 这是合法的,字段可选,读出来就是默认值(全开)。**不需要迁移。**

4. 无其他不可逆动作。两次目录搬迁都是 `git mv`,回滚就是 revert。

## 下一步(不在本单范围,给你个背景)

`components` 现在只有 `enabled`。idea.md 里还想要组件级配置(记忆是否进 Git、是否中心托管),
我**故意没加** —— 系统里还没有任何一处读它,没人读的开关是第二真相源。
形状已经留好(每个组件是对象不是布尔),等读它的人出现再加,不用迁移已有声明。
设计与判据见 [`docs/design/2-citizens/project.md`](../../design/2-citizens/project.md) §一个项目带哪些能力。
