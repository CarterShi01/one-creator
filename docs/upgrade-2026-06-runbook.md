# 升级 runbook：hermes-agent → v2026.6.5 + webui → 最新（2026-06）

> 我(CC)已离线完成所有"不需要 docker"的工作并验证;**docker 重建 + 浏览器验证留给你**。
> 本文 = 你重建时照着走的验证清单 + 已知 follow-up + 回滚。

## 一、做了什么 + "不丢改动"怎么保证

| 组件 | 旧 pin | 新 pin | 你的改动怎么保住 |
|---|---|---|---|
| **hermes-agent** | `c6501c0f4` | **`3c231eb39`（tag v2026.6.5）** | pin 是干净上游祖先(无 fork commit),OC 改动**只在 `hermes-patches/0001`**,`up.sh` build 时幂等打上 → **零丢失**,patch 已验证对 v2026.6.5 干净 apply |
| **hermes-webui** | `f1211e1f`(v0.51.267) | **`c5992af4`（oc-deploy)** | fork 有 20 个你的 commit(kanban-graph/team 面板/pure-chat);**merge upstream/master 进 oc-deploy**,逐冲突保你的改动(见下) |

两个 fork 已 push(`CarterShi01/hermes-{agent,webui}`),pin 可 re-clone。

## 二、hermes-agent:已离线验证(低风险)

- OC 用的 **23 个 `kanban_db` 函数 + 4 个 decompose 常量**在 v2026.6.5 **全部还在**。
- patch **干净 apply**。
- **OC 集成 selftest 全过**(对 v2026.6.5 + patch):`selftest_worker_context` ✅ · `selftest_team` ✅ · `selftest_bridge` ✅ · `selftest_runid` ✅ · `selftest_persona` 16/16。
- → brain-mcp/bridge/kanban 集成确认兼容。

## 三、webui:merge 冲突解法(4 文件)

| 文件 | 解法 | 你的改动 |
|---|---|---|
| `CHANGELOG.md` / `static/style.css` | union(两边都留) | kanban-graph CSS 保留 |
| `api/routes.py` 块1 | union | `_normalize_chat_mode`(pure-chat 定义)**保留** |
| `api/routes.py` 块2 | 取上游 | 上游把 runtime_adapter 抽成 helper;**pure-chat 的 chat_mode threading 需复核**(见 follow-up) |
| `static/panels.js` | 取上游 switchSettingsSection 重构 | **team 面板接线 git 自动合并保住**(面板列表含 'team'、lazy-load `loadTeamPanel()`、离开清理 `_teamStopLive`) |

**离线已验证保住的**:
- `static/panels.js` `node --check` ✅;`api/routes.py` `ast.parse` ✅(语法都过)。
- team 面板:列表/lazy-load/清理三处接线齐(line 255/264/239)。
- kanban-graph:`kanban-graph.js` 文件未动;`.edges` 板载在 server 侧 `api/kanban_bridge.py:260 _board_edges()` **未冲突、保留** → 图能画边。
- `_kanbanBoard` 全局在。

## 四、★已知 follow-up(浏览器验证 + 可能需重接)

1. **pure-chat(chat_mode threading)**:上游把 `runtime_adapter` start-run 抽成 helper,块2 取上游后,你原来在 inline 块里 `chat_mode=chat_mode` 的 threading 没了(定义 `_normalize_chat_mode` 还在)。
   → **验证 pure-chat 模式还能不能绕过大脑直连 router**;若不能,把 `chat_mode` 重接进上游新的 runtime_adapter helper 路径。这是唯一可能 regress 的功能。
2. **latent**:你 20 个 commit 的前端代码可能引用上游 217 commit 里删/改的函数(merge 不报、运行时才暴露)。靠下面浏览器清单兜。

## 五、你的验证清单(docker 重建 + 浏览器)

```bash
# 1. 重建(up.sh 会:打 hermes-patches 到 vendor → 建 agent base+cc → 建 webui from oc-deploy 工作树)
bash scripts/up.sh        # 或你的常用重建命令
```
逐项验:
- [ ] **脑 boot**:hermes-agent 容器起得来(上游把 API 拆 gateway+dashboard 两 server,留意启动)
- [ ] **kanban.db 迁移**:新增 `workflow_template_id`/`current_step_key` 列,原生有 auto-migration → 确认现有卡/数据没丢
- [ ] **webui 连上新 agent**(API 拆分后最大未知;连不上→看 webui 日志,可能要小改连接配置)
- [ ] 浏览器:**kanban 板正常** + **Board⇄Graph 切换 DAG 视图有节点有边**(你的 kanban-graph)
- [ ] 浏览器:**team 面板正常**(org graph + roster + 钻取)
- [ ] 浏览器:**普通 chat 正常**
- [ ] 浏览器:**pure-chat 模式**(★follow-up #1,大概率要你重接)
- [ ] `gen-profiles`/`install-team`:若原生 profile 分发格式变了,重跑物化

## 六、回滚(出问题)

```bash
# README pin 改回旧值即可,旧 commit 都在 fork 上:
git -C vendor/hermes-agent checkout c6501c0f4
git -C vendor/hermes-webui checkout 3084e5dd   # 旧 oc-deploy(merge 前)
# README.md 两个 pin 改回 c6501c0f4 / f1211e1f,重建
```
旧 webui oc-deploy(merge 前)= `3084e5dd`;旧 agent pin = `c6501c0f4`。
