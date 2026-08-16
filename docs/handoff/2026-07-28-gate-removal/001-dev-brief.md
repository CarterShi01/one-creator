---
ticket: 2026-07-28-gate-removal
seq: 001
side: dev
---

# 门机制整体拆除 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 这次做了什么(一句话)

**7 类永久硬门 + 分级 HITL 整体退役。** 创始人判定当前阶段不需要风险审批门。

执行层其实早在 2026-06-15 就已删空(`governance_check` / `HARD_GATES` / sticky-block
overlay,见 `docs/design/2-interfaces/interfaces.md`「已移除」节),只剩注入文本靠自觉 ——
**摩擦全留、保护为零**;且设计中「按证据单调放宽」的棘轮从未建成,系统永久冻在最保守档。
本次把剩下的**文本层与数据通路**一并删干净。

拆除后**实际安全水位不变**:原本就没有任何机器拦截。现存保护只剩
① **结构性隔离**(容器/暴露机拿不到 push 主干 / 钱 / prod 凭证)② **验证门**(tests/CI/健康检查)。

## 基于哪个 commit

```
one-creator@4d64897     拆除门机制:7 类永久硬门 + 分级 HITL 整体退役
```

## 请 core 执行

```bash
cd ~/workspace/one-creator          # 按核心机实际路径
git pull --ff-only

# ① 重生成 .gen —— dev 侧【刻意没做】,原因见下方「已知风险」
python3 team/materialize/compile/hermes/gen-profiles.py
bash    team/materialize/compile/views/gen-team.sh      # 内含 gen-roster-view + gen-portal-view

# ② 补跑 dev 侧跑不了的自测(Windows 开发机无 hermes_cli)
python3 brain-mcp/tests/selftest.py
python3 brain-mcp/tests/selftest_team.py
python3 brain-mcp/tests/selftest_planreq.py
python3 brain-mcp/tests/selftest_projector.py

# ③ 物化到各 CC 手(把 gate-discipline 从 settings.json 摘掉)
bash team/materialize/install/install-team.sh

# ④ Codex 侧重 apply(重生成 AGENTS.md,去掉铁律② + cockpit release 例外)
OC_CODEX_HOME=<staging> bash team/materialize/compile/codex/apply.sh
#    再把 staging 的 AGENTS.md + agents/*.toml ship 到盒子 CODEX_HOME
```

## 怎么算成功

1. **`.gen` 里不再有真门残留**:
   ```bash
   git grep -n '硬门' -- team/.gen
   ```
   预期只剩这几类**同名但不是 HITL 门**的:`mongolist`(传统蒙文≠西里尔编码门禁)、
   `ruthless-vc`(竞争模拟)、`team-builder` / `workflow-builder`(`validate_roster` / `wf_validate` CI 门)。
   **出现 `gate-discipline` 或「7 硬门」= 没重生成成功。**

2. **brain-mcp 四个自测全绿**(dev 侧因缺 `hermes_cli` 记为 SKIP,不是 PASS)。

3. **各手 settings.json 不再挂门 hook**:
   ```bash
   grep -c 'oc-gate-discipline' ~/.claude/settings.json    # 预期 0
   ```

4. **新开一个 CC 会话**,开场注入里**不再出现**「7 硬门」「待我 YES 的硬门」「不自动执行硬门卡」;
   只应看到「列卡住等我裁决的(blocked)」。

5. **Codex `$CODEX_HOME/AGENTS.md`** 的铁律只剩 ①②③(领卡回写 / 只 suggest 不自建卡 / 只在本卡 scope),
   **无** `BLOCKED: <门>`、**无** cockpit release 例外段。

## 怎么算失败(以及失败时请额外贴什么)

- 若 ① 仍能 grep 到 `gate-discipline`:贴 `gen-profiles.py` 与 `gen-team.sh` 的完整输出 + `git log --oneline -1`。
- 若 ② 任一自测红:贴**失败断言那一行 + 前后各 ~20 行**(不要贴全量)。
  重点看 `selftest.py` 里 `K.block(...)` 那条(我改了 reason 文案)与 `selftest_planreq.py`
  的 `refused` 断言(应仍为「不 refused」)。
- 若 ④ Codex apply 报错:贴失败命令 + 退出码 + 前后 ~20 行;注意本器要能查脑 `:8932`(squad_get)。

## 已知风险 / 不可逆动作

- **`.gen` 重生成的 diff 会比预期大,这是既有漂移不是本次引入。**
  dev 侧实测:仓库里 `team/.gen/portal.json` / `TEAM.md` / `roster.v1.json` **本来就是陈旧的**
  (TEAM.md 记 33 角色,实际已 38;路径还写着旧的 `materialize/views/`)。
  dev 侧**刻意没有重生成并提交** —— 因为 Windows 开发机没有大脑,重生成会**抹掉
  18 条 reflux 候选(`promote_cmd`/`learned_at`)与 26 条 suggestions**(那些来自活的运行态)。
  **请在核心机做,那里的数据是全的。** 重生成后请顺带确认 candidates/suggestions 没丢。

- **`~/.claude/hooks/oc-gate-discipline.sh` 文件会残留在各手上**。
  `cc/apply.sh` 只 prune `settings.json` 里的 `oc-*.sh` 条目、不删孤儿脚本文件。
  **不影响行为**(没被 settings 引用就不会执行),要干净可手动 `rm`:
  ```bash
  rm -f ~/.claude/hooks/oc-gate-discipline.sh
  ```

- **`install-team.sh` 仍会把 CC permission 写成 `bypassPermissions`** —— 这一条**没变**,
  本次没动权限策略(本来就是全放宽)。

- **不可逆动作**:无。本次全是文本/声明层删除,`git revert 4d64897` 可整体回滚。

## 顺带说明:哪些「门」**没有**动(别误伤)

「硬门」这个词在仓库里被过载了。以下同名机制**不是 HITL 审批门,全部保留**:

| 机制 | 它管什么 |
|---|---|
| `squad-gate` PreToolUse | 角色在不在本项目 squad = 能力可见性 |
| `reachability.py` | 远程手 × 非 t2 项目拒派 = 物理可达性 |
| `validate_roster` / `wf_validate` / `check_api_boundary` | CI 形检一致性 |
| `cc.sh lock` / `cc-headless-guard` | ③ headless 计费 = 封号红线 |
| 飞书 allowlist · inbound 信任×风险矩阵 | 挡**外部不可信输入**,不是挡创始人 |
| mongolist 编码门禁 | 传统蒙文 ≠ 西里尔 |

## 历史归档

`docs/hitl-governance.md` 已按 ADR 0057(顶层 superseded 必须删或搬 research/)
移到 **`docs/research/hitl-governance.md`**,带去锚定 banner + 退役理由。

里面值钱的是心智模型与两条硬数据(「0.8% 动作不可逆」「不可逆动作验证门 17% 漏报」),
未来若重建门从那里出发 —— 但**别照抄 §3 那份按动作名分类的七条清单**:
复盘的四起真实事故(oauth-shim 封号 / agent 自跑 `git reset` / 2026-07-27 fork bomb /
ADR 0060 冲掉 `/cto`)**没有一起落在那七条里**。
