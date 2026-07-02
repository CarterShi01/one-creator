> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# 落地执行方案 — `team/bridge/` 平台投影子系统重构

> **✅ 已落地并归档(2026-06-21,ADR 0036)。** 现状真相:统一投影器 `team/scripts/projector.py`(`project(manifest, engine)`,ruler 前置/self 兜底)+ Manifest IR `manifest.py` + 统一资源注册表 `resources.yaml`。本文下方旧引用(tools.yaml / capability_projector / bridge/plugins.yaml)是当时执行计划的语境,现状见 ADR 0036 与 [`design/platform-projection.md`](design/platform-projection.md) / [`design/team-meta-model.md`](design/team-meta-model.md) §8。原文保留作决策史。
>
> **执行计划(非设计现状)。** 让"加一路 L2 平台"成本最低、改动最简洁。
> 设计依据 = [`design/platform-projection.md`](design/platform-projection.md)(机制·§4 三刀 + §4.5 N 平台)
> + [`design/l2-platforms.md`](design/l2-platforms.md)(平台模型:两轴 profile×project · 内容 1.5 公民 · 自动化悬崖 · MCP 总闸)。
> 落地后回头把 `platform-projection.md` 的"现状"段更新 + 本文档归档。
>
> **进度(2026-06-19):Phase 0 ✅(hands.yaml 吸收 PLATFORM_TARGETS)· Phase 1 ✅(命令 spec 提层 bridge/commands)·
> Phase 2 ✅(project.sh→bridge/ 派发器 + bridge/cc/apply.sh adapter)· Phase 3 ✅(hooks.yaml→bridge/hooks.yaml 意图点)·
> Phase 4 ✅(brain-mcp/selftest_platform.py conformance + hands.yaml projection.adapter)· Phase 5 ✅(bridge/codex/apply.sh 骨架)。
> 全程行为保持(selftest_projector 29/29 + 物化逐字节一致;selftest_platform 10/10)。
> **§4.5 ✅**:描述符脊柱(selftest_platform 强制每引擎填齐 landing 两轴 + content + ambient + projector + adapter)+
> 后端可插拔(projection.projector: ruler|self,capability_projector.apply 按引擎分流)。
> 余下(外部依赖):真 Codex 接入(登录态 / .agents/skills 格式 / 原生 MCP 配置核实——骨架+描述符已就位)。**

## 目标 & 守的不变量

**目标**:加一路平台 = 填一条 `hands.yaml` 描述符 + 一个 adapter + 一个 conformance 自测;**brain-mcp 0 改动;不破坏 CC**。

**不变量(全程守):**
1. brain-mcp 零 `if-platform` 分支(红线,自测守)。
2. 描述符脊柱 = **profile×project 落点**;内容(skill/mcp/rules)/自动化(hook/命令)是挂在上面的标志。
3. 成本判据 = **平台原生能力**(ruler 是下界,不是判据);投影后端可插拔(`ruler | self`)。
4. **MCP = onboarding 硬门**;命令/hook 延后、不阻塞接入。
5. 全程**行为保持**:每期 CC 物化产物逐字节不变(`cc --apply` 到临时 `OC_CC_HOME` 前后 diff 为空)。

## 现状(ground truth,带 file:line)

- 两个 projector、两张平台表:
  - `team/scripts/project.sh`(246 行)派发 `cc|codex|brain`;`cc --apply`(`:18-202`)是 **CC 单体**(生成 agents/commands/hooks/settings + 注册 brain-mcp);tools→endpoint 段(`:204-246`)已 parametric(`wants()`)。
  - `team/scripts/capability_projector.py`(skill/tool/rules,经 ruler)自带**第二张平台表** `PLATFORM_TARGETS`(`:30-32`),与 `hands.yaml` 重复。
- `team/bridge/hands.yaml` 自标 **DRAFT / 未启用**(刻意推迟多引擎,"避免过早抽象")。
- 命令 spec 在 `team/bridge/cc/commands/`(多 surface,错层);hook 绑 CC event(`cc/hooks.yaml`)。

## 目标目录(重构后)

```
team/bridge/
  hands.yaml         # 单一平台真相源(吸收 PLATFORM_TARGETS;加两轴落点+内容/自动化标志+projector 后端)
  commands/            # 平台中立命令 spec(从 cc/commands/ 提层;surfaces: 选目标)
  hooks.yaml         # 平台中立"ambient 意图"声明(从 cc/hooks.yaml 抽象)
  project.sh           # 薄派发器:读 hands.yaml → materialize(platform) 调对应 adapter
  projector/           # 共享投影库 + capability_projector.py 并入(两 projector 合一处)
  platform_selftest.py # 每平台 conformance:实测 MCP 可达 + 12 意图可枚举 + brain-mcp 无 if-platform
  cc/                  # CC adapter:adapter.py(materialize_cc)+ event 映射 + hooks/*.sh
  codex/               # Codex adapter(Phase 5 骨架,真实现延后)
  README.md
```

## 分期(每期独立可提交,selftest + e2e dry 全绿)

### Phase 0 — 描述符统一(hands.yaml 吸收 PLATFORM_TARGETS),零行为变更
- 每个 engine entry 加 `projection:` 块:`landing:{profile, project:{repo,global}}`(两轴落点)、`content:{skills_dir,rules_file,mcp}`(内容各格原生位)、`ambient:{supported,mechanism}`、`projector: ruler|self`(后端)。
- `capability_projector.py` 删 `PLATFORM_TARGETS` dict,改读 `hands.yaml` 的 `projection.content`(消重复真相源)。
- 验证:`capability_projector.py --selftest` 绿;`project.sh cc --apply` 产物不变。

### Phase 1 — 目录提层(命令 spec 中立化),零行为变更
- `git mv team/bridge/cc/commands → team/bridge/commands`;`project.sh:96` 的 `_cmddir` 改指向;物化逻辑(按 `surfaces:` 过滤)不动。
- 更新引用:`selftest_layering`(命令路径)、`commands/README.md`、docs。
- 验证:`cc --apply` 仍装同样命令;e2e dry 绿。

### Phase 2 — project.sh 移位 + 派发器/adapter 接口
- `git mv team/scripts/project.sh → team/bridge/project.sh`;capability_projector → `bridge/projector/`。
- 把 `cc --apply` 单体(`:18-202`)抽成 `bridge/cc/adapter.py:materialize_cc()`;`project.sh` 变薄:读 `hands.yaml` → 按 `platform` 派发 `materialize_*`。tools→endpoint 段并入或保留。
- **过渡兼容**:`team/scripts/project.sh` 留 softlink → `../bridge/project.sh`(一版后删);grep-sweep 改所有引用(`oc-init.sh`/cron/`CLAUDE.md`/docs/upgrade-runbook)。
- 验证:`cc --apply` 前后 `~/.claude` diff 为空;`selftest_projector` 绿。

### Phase 3 — ambient 抽象(hook → 意图点)
- `cc/hooks.yaml → bridge/hooks.yaml`:每条声明 `intent: session-start|periodic-nudge|post-turn|pre-tool`(平台中立);CC adapter 持 `intent→CC event` 映射(session-start→SessionStart, periodic-nudge/post-turn→UserPromptSubmit, pre-tool→PreToolUse)。
- 不支持 ambient 的平台 → adapter 降级把意图写进 rules(standing 指令)。
- 验证:`cc --apply` 物化同样 hooks(映射回原 event);e2e dry 绿。

### Phase 4 — conformance 自测框架
- 新 `bridge/platform_selftest.py <platform>`:实测平台 MCP 端点 `tools/list` 可达 + 命中其 persona surface(:8930=9 / :8932=20)+ grep 断言 brain-mcp 无 `if platform`/`if ex ==`。接进 `run-selftests.sh`。
- 验证:`platform_selftest cc` 绿。

### Phase 5(可选·验证抽象,不碰真 Codex 登录)— Codex adapter 干骨架
- 写 `bridge/codex/adapter.py:materialize_codex()` 骨架:生成 `AGENTS.md` + MCP 注册命令 + ambient 降级成 standing 指令;`hands.yaml` codex 填 projection 块。
- `project.sh codex --apply --dry-run` 跑通 = **量化"加一路"真实代价**(一条描述符 + 一个 adapter 文件 + 一个自测,brain-mcp 0)。

## 爆炸半径(要改引用的地方)

`team/scripts/project.sh` 路径被引于:`team/bridge/cc/oc-init.sh`、cron(`register-capability-cron.sh`)、`CLAUDE.md`、`docs/*runbook*`、upgrade 文档、e2e。→ Phase 2 统一 grep-sweep + softlink 过渡。`hands.yaml` 从 DRAFT 升为 capability_projector 的 load-bearing 源(Phase 0 起)。

## 测试 / 验证

- 每期:`bash brain-mcp/run-selftests.sh` + `E2E_MODE=dry bash e2e/run.sh` 全绿。
- Phase 2/3 关键:**行为保持** = `cc --apply` 到临时 `OC_CC_HOME` 前后产物逐字节 diff 为空(证明纯搬迁,无语义变)。
- Phase 4/5:conformance 自测 + Codex dry-run 派发通。

## 重构后"加一路"的目标代价

```
① hands.yaml 一条 projection 描述符(两轴落点 + 内容支持标志 + projector 后端)
② 一个 conformance 自测(实测 MCP 可达 = 能当手)
③ [可选·延后] 命令/hook adapter —— 不阻塞接入
brain-mcp 仍 0 改动;adapter 代码降级为"ruler+两轴表达不了的真·异类"逃生舱。
```
