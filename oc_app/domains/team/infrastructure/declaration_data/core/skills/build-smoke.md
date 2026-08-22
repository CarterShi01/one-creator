---
name: build-smoke
description: 当 qa 角色领到一张 PR 审查卡、要回答"这次改动 build 没坏、服务起得来、基本能跑吗"时,用本 skill 跑确定性 build-health 冒烟——拉 PR 分支、装依赖、build、起服务/容器、打健康探针(HTTP/CLI/日志),如实出"人话"结论(绿/红+失败原文)。qa 拥有。这是 qa charter "审 PR build/健康/运行正确性,如实报失败" 的落地手艺:测运行行为,不评代码质量(那是 code-reviewer),不挖漏洞(那是 security)。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [qa, smoke-test, build-health, ci, honest-reporting]
---

# build-smoke

qa 的 PR build-health 冒烟:**最便宜的"它到底跑不跑"确定性证据**,排在重 E2E(playwright/qa-orchestra)之前。

> 核心戒律:**如实报失败**。冒烟绿了说绿,红了贴失败原文不美化;跑不动就说跑不动,别脑补"应该没问题"。

## 何时用
- qa 领到 PR 审查卡(合入前的运行健康门);
- 重 E2E 之前先确认 build/boot 基线(基线红就没必要往下测,直接退回)。

## 步骤
1. **读工作上下文 + 取分支**:从 `work_context`/Card 读任务、parents 与项目必读(`AGENTS.md`)；临时 run 无 Card 时直接使用输入上下文。取 PR 分支(worktree 或 `gh pr checkout <n>`),别污染主干。
2. **装 + build**:按项目约定(`npm ci && npm run build` / `make` / `docker compose build` / `pytest --collect-only` 看能否导入)。**build 失败 = 红,立即记失败原文**。
3. **起 + 探针**:起服务/容器(`docker compose up -d` / 启进程),打健康探针:HTTP `curl -fsS localhost:<port>/health`、CLI `--version`/`--help` 退出码、或日志里 boot 成功标志。给合理超时,别无限等。
4. **基本流冒烟**:跑 1–3 条最关键 happy-path(登录/核心端点/主命令),确认不 500、不崩。**不**做穷举功能测试(那是更重的 E2E)。
5. **收尾清理**:`docker compose down` / kill 进程 / 删 worktree,别留垃圾占资源。
6. **出人话结论 + 回执**:写"绿/红 + 证据":红就贴**失败命令 + 原始报错前若干行**;绿就说清"build ✓ / boot ✓ / 探针 ✓ / 冒烟 N 条 ✓"。有持久 WorkItem 时用 `work_signal(sig="done", result=...)`；环境问题阻塞则用 `work_signal(sig="blocked", reason=...)`。临时 run 只返回结果，不伪造卡状态。

## 纪律
- **如实报失败**(qa 头号戒律):贴真实输出,不改写、不乐观估计;skip 了就说 skip。
- **测运行,不评质量/不挖洞**:代码好不好 → code-reviewer;有没有漏洞 → security;本 skill 只答"跑不跑、起不起、基本流通不通"。
- **基线红即止**:build/boot 红就退回作者,别在坏基线上硬测下游。
- **最小改动 + 清理**:只为冒烟做必要操作,跑完清干净;`df -h /` 看磁盘别撑爆(大 fan-out 前尤其)。
