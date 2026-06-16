---
description: "把这次会话学到的高价值结论回流进可移植的脑(任何 CC 会话都能用,含 plain claude;别锁死在本地)"
argument-hint: "<一句话结论> [role]"
surfaces: [cc]   # per-hand 物化;不进 Hermes(Hermes 学习=原生闭环,reflux 是纯手侧假肢,见 README)
---

# /learn — 把学到的回流进脑(ADR 0021 reflux,不锁死在本地 CC 记忆)

你这次会话若学到了**会改变未来跨任务决策**的高价值结论 / 教训 / 用户偏好 / 可复用做法,
用它回流进**可移植的脑记忆** —— 而不是让它锁死在 CC 本地 `~/.claude`(=撞使命「不锁死」)。

**任何 CC 会话都能用,包括 plain `claude`**:brain-mcp 已用户级常驻注册(P1),所以你不必先进 OC 工作
模式、不必在 OC 仓里。只上浮**结论**,细节留原处(联邦记忆,引用而不吞并)。

## 做法

1. 把 `$ARGUMENTS` 读成「一句话结论」+(可选)末尾的 **role**(这条学习归属的职责/座位,如 `dev`;
   不传 = `general`)。
2. 调 `mcp__brain-mcp__reflux_deposit(content="<一句话结论>", role="<role 或省略>", title="<可选>")`
   —— 落进**当前项目的可移植记忆**(`hermes-home/projects/<slug>/memory.md`,git 备份)+ 排进每周
   reflect 回放摘要(喂活 Hermes 学习闭环)。slug 按 cwd 自动(非 OC 仓 = 目录名)。
   - ⚠️ 裸客户端(脚本/curl)调要显式带 `project=`;真 CC 会话报 roots,按 cwd 自动解析,不用带。
3. 一句话回我:**回流了什么、归到哪个项目 / role**。

## 边界(别乱塞)

- **跨项目的【全局】事实 / 用户偏好**(不属于某一个项目)→ **不走这条**,归全局记忆层
  (`MEMORY.md` / `USER.md`,另行精选有界);reflux 只收**项目级**学习。
- 可复用的【做法 / 流程】→ 每周 reflect 会据 role 把它沉淀成**该职责的 skill**(skill 按职责私有)。
- 只是这次对话的临时细节、或代码/历史已记录的 → 不用回流。
