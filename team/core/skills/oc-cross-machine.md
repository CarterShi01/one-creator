---
name: oc-cross-machine
description: 跨机协作纪律——CC(Ubuntu 主控/设计权威)↔ Codex(Windows 暴露执行机,只读 pull)↔ Windows 本地开发机(有 push 权)三台机器别混;交接槽 docs/handoff/ 的消息协议(单文件不改、序号全局递增、日志打码规则)。凡涉及"设计在一台机、执行在另一台机"或要读/写 docs/handoff/ 的活先读这个。原是 CLAUDE.md 常驻段,渐进式暴露重设计(2026-08-07)搬到这里按需读。
version: 1.0.0
license: internal
metadata:
  hermes:
    tags: [cross-machine, handoff, workflow, system]
---

## 跨机协作:CC(Ubuntu)设计 ↔ Codex(Windows)执行(git 当总线)

凡"一台机设计、另一台机执行"的跨机任务,按 [`docs/cc-codex-collab-standard.md`](docs/cc-codex-collab-standard.md):
- **Ubuntu VPS = 主控/开发机**:CC + Hermes + one-creator 开发,**设计权威**(出 spec、写文档、commit、push)。
- **Windows Server VPS = 皇冠明珠/暴露执行机**:Codex 辅助,装 app/登录态/四层 MCP,**只 `pull` 照做、对 repo 只读不给 push 权**(暴露机被攻陷也炸不了 repo)。
- **Windows 开发机(本机,非 VPS)= 本地非暴露开发机**:读 brief、跑实现,**可 `commit`/`push`**(走 WSL 的 SSH 钥匙)。
  > ⚠️ 三台机别混(2026-07-26):只读约束是给**暴露的 Windows Server VPS**的、**保留**;本地 **Windows 开发机**另一台、有 push 权。钥匙安全 = 本机的新信任边界。
- **介质 = git(one-creator repo)**:两机不互 SSH、不共享盘,只经 git 交接;文档是唯一契约。
- **文档铁律**:跨机 runbook 里 **CC 侧 prompt 与 Codex 侧 prompt 物理分开、各自整段贴给对应 agent**,不混写。


## 交接槽:开工前先看 `docs/handoff/`(两端唯一的消息通道)

**本文件是常驻原则,不是消息通道** —— 它没有"这次部署炸在哪"的位置。
凡「Windows 开发机开发 → 核心机部署 → 回报问题 → 再改」这条来回,走
[`docs/handoff/`](docs/handoff/README.md)。**每次会话开工前先 `git pull` 并看一眼有没有轮到自己的球。**

- **一条消息一个文件,推上去就不再改**:`docs/handoff/<单子>/<三位序号>-<dev|core>-<brief|report>.md`,
  序号**全局递增、两端共用**(`005-dev-brief.md` → `006-core-report.md` → `007-dev-brief.md`)。
  改已推的文件 = 对方在 `git status` 里看不见,必漏读;新消息是新文件,藏不住。
  要更正就写下一条,并在开头点明"更正 00N 的哪一点"。**绝不改对方的文件。**
- **轮到谁 = 看最后一条**:`ls <单子>/ | sort | tail -1`。是 `*-dev-brief.md` → 球在核心机;
  是 `*-core-report.md` → 看它的 `status`(`needs-dev` 球在 Windows / `in-progress` 核心机还在做 / `done` 关闭)。
  没有共享状态文件、没有各记各的轮次 = 没有那两个冲突点。
- **日志硬规则**:只贴最小可诊断片段(失败命令 + 退出码 + 前后各 ~20 行,超 100 行说明还没定位);
  token/密码/cookie/authkey/`.env` 全文**一律打码**;**已泄漏的先轮换再说**(git 历史抹不掉)。
- **结论上浮**:handoff 是流水不是索引。会影响未来决策的结论**必须**上浮到 ADR/runbook,handoff 只留指针。
