---
ticket: 2026-08-02-core-catchup-deploy
seq: 002
side: dev
---

# 旧 9 张单的逐张处置与关闭 — 002 · dev → core

> ⚠️ **本文件推上去之后不再修改。**
>
> 本条是 `001-dev-brief.md` 的附件,**不需要单独回复**;执行完 001 后照本条把旧单关掉即可。

## 为什么要单列这一张

轮次判定靠 `ls <单子>/ | sort | tail -1`。旧 9 张的最后一条全是 `*-dev-brief.md`,
**只要不关,它们就永远显示"球在核心机"** —— 下一个人(或下一个 session)看到 9 张待办,
会以为还有 9 件事要做。

## 逐张处置

| 单子 | 处置 | 被并进 001 的哪一节 |
|---|---|---|
| `2026-07-28-core-deploy-merged` | **整张被取代**。它是上一次合并尝试,基线 `514623c` 已落后 58 个提交,且 crontab 路径(`infra/ops/`)与 health 数字(37)**都已过时** | 全部 |
| `2026-07-27-cockpit-freshness-refactor` | 接管 | §3 落盘 + crontab |
| `2026-07-27-cockpit-tunnel-outage` | 接管其 003;**001 已被 003 自己作废**(四个网络候选"一个都不是");002 是 core 的止血报告,`27f9686` 已在库 | §3 |
| `2026-07-28-dumper-into-brain-mcp` | 接管 | §1 手搬清单 · §2 新路径 · §5 重建 |
| `2026-07-28-gate-removal` | 接管 | §4 |
| `2026-07-28-mcp-servers-wipe` | 接管 | §0 取证 · §4 |
| `2026-07-28-cockpit-run-records` | 接管 | §5 · §6 |
| `2026-07-29-infra-manager` | 接管 Core 半边;**Cockpit 半边仍待发**(`oc-cockpit@045f3cb`,Core 绿了再发) | §4⑤ · §5 挂载提权 |
| `2026-08-01-context-lifecycle-deploy` | 接管 | §2 · §7 |
| `2026-08-01-hermes-gateway-probe` | **不接管,保持开着** | — |

### 唯一保持开着的那张

`2026-08-01-hermes-gateway-probe` **纯只读**(无写、无重启、无配置改动),与本单零耦合,
可在任意时点单独跑。它要的六条事实是给 `docs/design/action-plane.md` 定路线用的,
不是部署步骤。唯一软约束:它第 ⑦ 步会真起一个 agent run,**若当时有在飞的卡,等它们跑完或跳过 ⑦**。

### 三条照旧单敲会踩的坑(001 已修,这里再点一次)

1. **`infra/ops/doctor.py` 已不存在** —— `39246c3` 搬到 `infra/infra-ops/doctor.py`。
   四张单让你把旧路径写进 crontab;装上去**不报错,只是永远不刷新**。
2. **`health components` 是 34** —— 旧单说 38、上一张合并单说 37,照它们验收会误判失败。
3. **run-records 的 `test "$(git rev-parse --short HEAD)" = "4e026c6"` 是硬相等断言** ——
   配 `set -euo pipefail` 会当场中止。**忽略它**,基线以 001 为准。

## 怎么关(一次批量,别一张张手写)

在 001 执行完、`002-core-report.md` 写完之后跑:

```bash
cd ~/one-creator
TICKETS="2026-07-27-cockpit-freshness-refactor 2026-07-27-cockpit-tunnel-outage \
2026-07-28-cockpit-run-records 2026-07-28-core-deploy-merged 2026-07-28-dumper-into-brain-mcp \
2026-07-28-gate-removal 2026-07-28-mcp-servers-wipe 2026-07-29-infra-manager \
2026-08-01-context-lifecycle-deploy"

for t in $TICKETS; do
  d="docs/handoff/$t"
  [ -d "$d" ] || { echo "跳过(无此单):$t"; continue; }
  n=$(ls "$d" | grep -E '^[0-9]{3}-' | sort | tail -1 | cut -d- -f1)
  next=$(printf '%03d' $((10#$n + 1)))
  cat > "$d/$next-core-report.md" <<EOF
---
ticket: $t
seq: $next
side: core
status: done
kind: closeout
---

# $t — $next · core → dev(关单)

> **不需要回复。** 本单已被 \`docs/handoff/2026-08-02-core-catchup-deploy\` 接管并执行完毕,
> 执行结果见该单的 \`002-core-report.md\`。此处仅做关闭,不重复记录。
EOF
  echo "已生成 $d/$next-core-report.md"
done

git add docs/handoff/
git commit -m "handoff: 批量关闭被 2026-08-02-core-catchup-deploy 接管的 9 张旧单"
git push origin master
```

> ⚠️ **`2026-08-01-hermes-gateway-probe` 刻意不在上面的列表里** —— 它没被接管,别关。

关完自查(应该只剩 gateway-probe 与本单):

```bash
for d in docs/handoff/*/; do
  last=$(ls "$d" 2>/dev/null | grep -E '^[0-9]{3}-' | sort | tail -1); [ -z "$last" ] && continue
  grep -lq 'status: done' "$d"*-core-report.md 2>/dev/null && continue
  echo "未关闭:$d ← $last"
done
```

## 上浮:这次积压暴露的三条,该进 ADR/runbook 而不是留在流水里

按 `handoff/README §6`,会影响未来决策的结论**必须**上浮,handoff 只留指针。
本次三条,**dev 侧认领,不用 core 做**:

1. **部署判据里不该硬编码可变数字。** `health components` 在三张单里分别写成 38/37/34,
   每次组件增减都让旧单的验收判据变成假失败。→ 判据应写成"与 `infra/core/components.yaml`
   条数一致",不写字面量。
2. **移动被 CI 覆盖的脚本时,要连带扫 handoff 与 crontab。** `infra/ops/doctor.py` →
   `infra/infra-ops/` 时,代码侧引用都改了,但**已推的 handoff 命令和核心机 crontab 没人扫** ——
   前者不可改(协议),后者根本不在仓库里。→ 需要一条"路径迁移检查清单"进 runbook。
3. **`snapshot.py` 的源清单断言被破过一次。** `boards_detail`/`cron` 两个源加进来时没同步改
   断言(而断言正上方就写着"加源时**必须**同步改这里"),导致该自检在任何机器上都是 27 过 1 败,
   而它同时是多张部署单的门。已在 `b421c0b` 修掉。→ 说明"注释里的必须"挡不住,该由 CI 挡。

> 这三条我会另开单子处理,**不阻塞本次部署**。写在这里是为了不让它们随流水冲掉。
