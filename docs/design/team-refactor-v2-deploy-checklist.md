---
doc: design
title: "team 元模型 v2 部署 checklist(founder 执行,盯着跑)"
adrs: ["0034"]
last_reconciled: "2026-06-20"
---

# team v2 部署 checklist

> 部署 ADR 0034 v2 到 live(Ubuntu 主机)。**低风险**:team artifacts 对 v1 字节级相同;brain-mcp 改动向后兼容(`OC_MCP_PERSONA` 照常)。
> 每步带验证 + 回滚。founder 在终端执行(`!` 前缀或自己开窗口)。容器挂的是**主目录** `/home/claude-user/workspace/one-creator`,非 worktree。

## 前置(已完成,worktree 侧)
- [x] 3 commit 在 `work/oc-cc-smoothness`:`6c6d68c` `cb1b92e` `9427ed6`
- [x] selftest 全绿:roster_resolver / surface / validate_roster / layering(容器内运行档:hand==HAND_SURFACE·orch==COCKPIT_SURFACE)/ persona 12/12 / validate-adr 34/34
- [x] 一次性容器端到端:27 profile boot · skills 裁剪含组级继承 · 路由 80.6%==v1

## 步骤 1 — 把 v2 merge 进主目录(容器挂的工作树)
```bash
cd /home/claude-user/workspace/one-creator
git status                                  # 确认干净(无未提交改动)
git merge work/oc-cc-smoothness             # 干净 merge:零代码冲突(岔路仅 3 docs commit)
git log --oneline -4                        # 应见 v2 三个 commit
```
- **验证**:`grep -m1 '^axes:' team/core/roster.yaml` → 有 `axes:`(=v2 已在主目录)。
- **回滚**:`git merge --abort`(若冲突)或 `git reset --hard ORIG_HEAD`(merge 后想撤)。

## 步骤 2 — 部署 brain-mcp(源码挂载,改 .py 只需 restart)
> server.py 是 .py 改动且源码挂载 → **restart 即可,无需 --force-recreate**(env 未变,OC_MCP_PERSONA 照旧)。
```bash
cd /home/claude-user/workspace/one-creator
docker compose restart brain-mcp brain-mcp-orchestrator
docker compose logs --tail=20 brain-mcp                 # 看有没有 import/启动报错
```
- **验证(失明不变式仍立)**:
  - 手面 :8930 —— 真 CC 手 `tools/list` 应 = **恰好 9 个执行意图**(work_*/learn_deposit/recall_*),无 team_*/写原语。
  - 座舱 :8932 —— 应含 team_*。
  - 快速核(容器内):`docker compose exec -u hermes hermes-agent bash -lc 'cd /one-creator/brain-mcp && /opt/hermes/.venv/bin/python3 selftest_layering.py | tail -3'`(应见 hand==HAND_SURFACE / orch==COCKPIT_SURFACE)。
- **回滚**:`git reset --hard ORIG_HEAD` + `docker compose restart brain-mcp brain-mcp-orchestrator`。

## 步骤 3 — 部署 team(re-materialize v2 profiles 进 live hermes-home)
> install-team 单向 git→机器,备份既有(SOUL.md.bak / config.yaml.bak)。读 /one-creator/team(merge 后=v2)。
```bash
cd /home/claude-user/workspace/one-creator
docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh --all
```
- **验证**:
  - 输出应见 27 角色 `✓` + 每角色 `skills 裁剪为: ...`(组级继承:architect 含 software-development、devops 不含)。
  - 抽查 `hermes-home/profiles/architect/config.yaml` 的 toolsets/mcp 已合并(live 有 config.yaml 故合并生效,与 throwaway 不同)。
  - 重生成 handoff_roles 同步:`docker compose exec -u hermes hermes-agent bash -lc 'cd /one-creator && /opt/hermes/.venv/bin/python3 team/scripts/gen-handoff-roles.py'` → 22 角色;若 hermes-home/config.yaml 的 kanban.handoff_roles 需更新则贴进去(改 config 后须 docker restart hermes-agent)。
- **回滚**:`git reset --hard ORIG_HEAD` + 重跑 install-team(或从 .bak 恢复)。

## 步骤 4 — 冒烟(端到端保功能)
- [ ] webui 切 cto → 给个目标 → 看是否拆卡派给对的角色(路由 80.6% 基线)。
- [ ] 一只 CC 手领卡(work_next→work_context→work_signal)走通 = 失明手面够用。
- [ ] reflux:手 learn_deposit 一条 → 回流不断(契约 #1)。

## 步骤 5 — 收尾
- [ ] 一切正常 → 可把 `work/oc-cc-smoothness` 合进 master(git 卫生,按你习惯)。
- [ ] 更新记忆 [[team-meta-model-v2-refactor-landed]]:标 deploy 完成。

## ⚠️ 本次未部署(后续增量)
- **完整 role-in-URL**(单进程按连接 /p/<principal>/role/<role> 发不同面 + partner 单独收权):需 FastMCP 多挂载,本批是双实例 env 部署(行为不变)。
- **2.4 团队组成**(合并混淆角色 / 加中间 orchestrator):eval 数据已备,押后。
