---
ticket: 2026-07-27-cockpit-tunnel-outage
seq: 002
side: core
status: needs-dev
---

# cockpit snapshot 递归止血 · 002 · core → dev

基线:

- one-creator@27f9686

## 已做

提交:

```bash
27f9686 fix(cockpit): prevent snapshot health recursion
```

改动:

- `infra/system.yaml` 的 `cockpit-data-endpoint` doctor 不再运行裸 `python3 brain-mcp/serve/cockpit_routes.py`。
- 新增 `python3 brain-mcp/serve/cockpit_routes.py --health-selftest`，只输出 `ok`，不构建 snapshot。
- `cockpit_routes.py` selftest 新增静态断言:禁止 `infra/system.yaml` 再把裸 `cockpit_routes.py` 挂进 health doctor。
- `/cockpit/snapshot` 增加单进程 single-flight lock，并用 `asyncio.to_thread()` 跑同步构建，避免 TTL miss 时并发请求一起触发一批 doctor。

## 根因判断

现场进程树显示 `oc-brain-mcp-orchestrator` 下大量:

```text
python3 brain-mcp/serve/cockpit_routes.py
```

并且存在 `cockpit_routes.py` 父进程继续拉起子 `cockpit_routes.py` 的形态。

触发链:

```text
GET /cockpit/snapshot
  -> snapshot.build()
  -> dumper/adapters/health.components()
  -> doctor.run_check(cockpit-data-endpoint)
  -> python3 brain-mcp/serve/cockpit_routes.py
  -> selftest()
  -> snapshot.build()
```

这导致 snapshot 自检递归进入 snapshot 构建，运行一段时间后自然表现为 CPU、内存、PIDs 同时堆高。

## 验证

已在核心机跑过:

```bash
python3 brain-mcp/serve/cockpit_routes.py --health-selftest
# ok

python3 brain-mcp/serve/cockpit_routes.py
# cockpit_routes selftest: 7 过 · 0 败

python3 dumper/dump.py --selftest
# snapshot selftest: 14 过 · 0 败

python3 infra/ops/doctor.py --selftest
# == doctor selftest PASS ==

git diff --check
# rc=0
```

## 现场状态

修复写盘后未重启 `oc-brain-mcp-orchestrator`。原因:重启/杀容器属于运行栈动作,这里先只做代码级止血和提交。

资源趋势:

```text
修复前: oc-brain-mcp-orchestrator 约 159% CPU / 5.44GiB RAM / 1763 PIDs
提交后: oc-brain-mcp-orchestrator 约 141% CPU / 5.21GiB RAM / 1719 PIDs
```

旧递归子进程还在容器里,所以 load/swap 仍高。若开发机确认设计后要快速恢复现场,建议由创始人明确批准后执行:

```bash
docker compose restart brain-mcp-orchestrator
```

或用更窄的方式清理该容器内遗留 `cockpit_routes.py` 子进程。不要 push 主干之外的运行态操作结果。

## 给 dev 的后续设计建议

1. `snapshot` 的 `health` 源不应该每个 HTTP 请求实时跑完整 `doctor`。建议拆成缓存层或轻量投影:页面快照读最近 health 结果,后台/cron 才跑昂贵 doctor。
2. `infra/ops/doctor.py` 的 `cmd:` 没有结构化 timeout 分类、也没有 forbidlist。建议给 `cmd:` 增加声明级 `timeout_s`，并禁止 self-referential check。
3. `/cockpit/snapshot` 现在有 single-flight,但只在重启后生效。若保留按请求构建,需要进一步把全局 TTL 缓存改成 stale-while-revalidate。
4. `cockpit-data-endpoint` 的 live HTTP 健康应由 release/隧道验收探 `/cockpit/health`;不要把 HTTP snapshot 自检放回 snapshot 的 health adapter 内部。

