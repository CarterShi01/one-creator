---
ticket: 2026-08-02-card-handoff-verify
seq: 001
side: dev
---

# 卡间交接通道(summary)修复 + 三项只有核心机能做的验证 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 背景(30 秒)

调研「魔改把卡派给 CC/Codex 后,卡间信息传递还成不成立」的结论:

- **读侧完好** —— `work_context` 复用同一个原生 `build_worker_context`,外部手拿到的 6 项 brief 与原生 worker 等同。
- **写侧被收窄** —— 卡间交接的唯一载荷是父卡的 `handoff_summary`,而:
  - `work_signal` **没有 `summary` 参数**,手写不出结构化交接;
  - `bridge.tick` 位置传参调 `complete(result)`,`summary` 恒为 `None` → 外部卡**永远**走回退分支;
  - `result` 还是 optional,缺了就静默塞 `"done (external hand)"`,下游子卡会把这七个字当成上游真实产出读
    (子卡除 parent-handoff 外**没有任何**上游信息 —— Hermes 刻意不传聊天上下文)。

代码侧已修(见下方 commit)。但有 **3 件事只有核心机能验**,因为 `vendor/hermes-agent` 是 gitignored、
Windows 开发机(含 WSL)全盘无此源码,`hermes-home/config.yaml` 也只在你那儿。

## 基于哪个 commit

```
one-creator@73de83c   fix(handoff): 打通外部手 → 子卡的交接通道(summary 透传 + 缺失不静默)
                      + 随后一个 docs commit(同步 inner-outer-loop-contract / codex-onboarding-runbook /
                        hermes-orchestration-mechanics 三处对手的指引)
```

## 请 core 执行

```bash
cd <one-creator repo>
git pull --ff-only

# ── ① 最重要:跑新测试。它会实证 vendor 里那条回退分支到底存不存在 ──────────────
OC_HERMES_SRC="$PWD/vendor/hermes-agent" PYTHONPATH=brain-mcp \
  python3 brain-mcp/tests/selftest_handoff_chain.py
# 失败时它会自动 dump 三个子卡的 context 原文 —— 请整段贴回来

# ── ② 读源码复核(vendor 只有你那儿有)────────────────────────────────────────
grep -n "handoff_summary" vendor/hermes-agent/hermes_cli/kanban_db.py
grep -n "def build_worker_context" -A 80 vendor/hermes-agent/hermes_cli/kanban_db.py \
  | grep -nE "summary|result|parent"

# ── ③ 补丁配置是否被 restructure 弄失效(560b93e 把 bridge.py 挪了目录)─────────
#     patches/README.md:35 仍写 "python /one-creator/brain-mcp/bridge.py",
#     但文件现在在 brain-mcp/bridge/dispatch/bridge.py
grep -n "handoff_worker_cmd\|handoff_roles\|handoff_skill" \
  "${HERMES_HOME:-$HOME/.hermes}/config.yaml"
sudo docker compose exec hermes-agent ls -l /one-creator/brain-mcp/bridge/dispatch/bridge.py

# ── ④ 回归(vendor 在 → full 模式,会把新测试一起收进去)──────────────────────
bash brain-mcp/run-selftests.sh
```

## 怎么算成功

- **①** `== 10/10 checks passed ==` + 末行 `✅ 外部手 → 子卡 的交接链全程可用(summary 优先 · result 回退 · 缺失不静默)`
- **②** `handoff_summary` 那行确实是 `summary if summary is not None else result` 之类的回退写法
- **③** `config.yaml` 里的 `handoff_worker_cmd` 指向**存在的**路径,且 `ls` 那条能列出文件
- **④** 全绿(或只剩你已知的既有红项 —— 顺带说一句本机 `selftest_platform` 11/13 是 Windows 路径问题,与本次无关)

## 怎么算失败(以及失败时请额外贴什么)

**① 的 case B 若红,这是最要紧的信号,别当测试 bug 处理:**

> `★★B: 只给 result → 子卡仍读到 RESULT(证明 summary→result 回退分支存在)`

它红 = **回退分支不存在**。结合"桥在本次修复前从不写 `summary`",意味着:
**过去每一张外部执行的卡,其下游子卡的 parent-handoff 一直是空的。**
而 OC 的叶子角色几乎全是 `hand: claude-code`(`docs/design/1-citizens/workitem.md:51`),
所以受影响的是**主路径**,不是边缘情况。
→ 请**立刻停在这里回报**(贴 ①的完整输出 + ②的 grep 结果),别继续往下推部署,我这边要改设计。

其余失败请贴:
- **① 任何 case 红** → 整段输出(含它自动 dump 的 context 原文,那是判断原生到底渲染了什么的唯一依据)
- **③ 路径对不上** → `config.yaml` 里那几行的原文(打码无关字段)+ 容器内 `ls` 的报错。
  这条如果坏了,dispatcher 会 spawn 一个不存在的路径 → 子进程立刻退出 →
  按 bridge 的硬约束(`NEVER exit while running except via complete/block`)**直接触发协议违规断路器**。
- **④ 新红项** → 失败测试名 + 末 15 行

## 已知风险 / 不可逆动作

- **`work_signal` 的 MCP 工具签名变了**(多了 `summary`)。手侧要重连 brain-mcp 才看得到新参数;
  brain-mcp 需重启后生效。**向后兼容**:`summary` 是可选的,老调用方(只传 `result`)行为不变。
- **本单不含任何不可逆动作** —— ①②③ 全是只读检查,④ 只跑测试(用 tempdir,不碰真实看板)。
- 若 ③ 发现路径确实失效,**改 `config.yaml` 前先存一份**;那是 hermes-home 版本控制的文件,
  改完记得让 cron 备份跑一次。
