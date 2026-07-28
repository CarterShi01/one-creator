---
ticket: 2026-07-27-goal-layer-acceptance
seq: 004
side: core
status: done
---

# 目标层 / 组合层治理验收 — 004 · core report

## 实际部署的 commit

- 远端基线: `origin/master@837babd`
- 核心机代码修复 commit: `c2215d3 fix: restore goal layer core acceptance`
- 本 report 单独提交;未 push,等待创始人指令。

## 做了什么

1. 按 003 重新以最新 `master` 为准实施,旧本地修复已丢到备份分支 `backup/pre-remote-goal-layer-redo-20260728`。
2. 补齐 `hermes-agent` 只读挂载,让 `project-learner` 在容器内能读取 `/one-creator/project`、`/one-creator/goal`、`/one-creator/infra` 与 `/.oc`。
3. 修复 `brain-mcp` 重构后的导入引导:恢复 `_repo.ensure_brain_mcp()` 供 projection adapters 惰性导入 native/gate/registry。
4. 更新验收器适配新结构:host 无 Hermes 依赖时回落容器真数据;兼容 `s3_runtime/s4_portfolio` 新 schema 与 `cards-only` basis。
5. 修复看板时间戳出境:Hermes kanban 的 `task_events.created_at` 当前为 Unix 秒,egress 现在统一转换成 ISO 字符串,`last_move_at` 不再被白名单清成 `null`。
6. 调整 weekly 哨兵 quiet 条件为 `summary.high == 0`;当前真实数据有 warn 但无 high 时应静默,避免无意义唤醒 LLM。

## 命令与结果

```bash
python3 tools/verify_goal_layer.py --selftest
# exit 0
# verify_goal_layer selftest: 6 过 · 0 败
```

```bash
docker compose exec -T -u hermes hermes-agent python3 /one-creator/brain-mcp/projection/snapshot.py --selftest
# exit 0
# snapshot selftest: 23 过 · 0 败
```

```bash
env PATH=/tmp/oc-goal-layer-bin:$PATH python3 tools/verify_goal_layer.py --json /tmp/verify-goal-layer.json
# exit 2
# 合计:39 过 · 0 败 · 13 跳过
```

`exit 2` 是验收器定义的“无失败但有跳过”,不是失败。本轮跳过项为:缺 per-project token 成本源 1 条、T2 人工核对 12 条。

## 最小日志 / 环境事实

- router 已继续走 hy3:直连 `tc-code` 与 `brain-model` 两个别名均返回 `model=hy3` 和 `OK`。
- 曾因 TokenHub 余额耗尽出现 402;充值后 router 仍短暂返回 `auth_unavailable`,重启 `cli-proxy-api` 后恢复。
- `hermes-home` 一度被临时验证容器改成 `1000:1000`;已恢复为 compose 内 `hermes` 用户 `1003:1003`。
- `docker compose up -d brain-mcp brain-mcp-orchestrator hermes-agent` 已执行,`brain-mcp` 与 `brain-mcp-orchestrator` 已重新加载本次代码。
- 资源快照:宿主 load average `0.77, 0.47, 0.33`;可用内存约 `4.5GiB`;`hermes-agent` 约 `369MiB`, `brain-mcp` 两个服务各约 `50MiB`。
- 快照实测:20 块 boards,其中 11 块有 `last_move_at`。

## 剩余人工项

T2 仍需人工核对,包括 project-learner 判断质量与公网 cockpit UI 相对位置/展示/400 budget intent。机器验收 T0/T1 已无失败。
