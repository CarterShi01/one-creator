---
description: "把这次 session 踩的坑/摸出的流程,蒸馏成一条 skill,经你确认后写进 team 资源中心(唯一真相源)"
argument-hint: "(无需参数;可选:一句话提示这次想沉淀什么)"
# surfaces 退役(flat-artifact-kinds):投哪些手 = resources.yaml hand label + capability-matrix。codex 无 slash → adapter 降级成 AGENTS.md 指令(读本 spec 照做)
---

# /learn — 把这次 session 学到的,蒸馏成一条 skill 进资源中心

这是**人工策展**入口:由你主动触发,我(手)读这次 session + 项目记忆,蒸馏出**一条成型 skill**,
**停下来给你看 + 问你给谁用**,你点头了才写进 **team 资源中心**(`team/core/resources.yaml` + `team/skills/`,
唯一真相源)。写进去后跑 install-team,它就发到相关角色。

> 跟"自动学习"分工:那条是后台 hook 顺手记一句、每周 Hermes 慢慢炼(放角色 profile 当候选);
> **这条是你拍板的高质量入口,直接进真相源。**

## 做法(必须停下来等我确认)

1. **读料**:回顾**这次整个 session**——踩过的坑、摸出来的可复用流程/做法;需要时 `recall_memory` 看项目记忆补充。
   (`$ARGUMENTS` 若给了提示,就聚焦它。)
2. **蒸馏一条 skill 草稿(用官方 skill-creator 那套,别自己手搓)**:你平台若有原生 skill-creator
   (CC 的 `/skill-creator`、Codex 自带的)就**走它的工作流**(抓意图→访谈→写 SKILL.md);没有就照下面这套
   **Anthropic/OpenAI 趋同的最佳实践**自己产一个成型 `SKILL.md`:
   - **`description` 是触发器**——写得**主动一点**(模型倾向欠触发),一句话含**做什么 + 何时/在什么场景用**。
   - **只写 agent 不知道的**(它已经很聪明,别灌显而易见的)——聚焦本项目特有的坑/约定/流程。
   - **祈使句 + 讲清"为什么"**,别堆 `MUST/ALWAYS` 全大写;讲了 why,模型能推广到没写到的情况。
   - **渐进披露**:正文精炼(理想 <500 行);大块细节拆到附带文件、按需引。
   - **`name` 小写连字符**(≤64 字符,如 `oc-e2e-demo-calc-conv`);内容别超出 description 说的范围。
3. **★停下来★**,把草稿摆给我看,并问我两件事:
   - **收不收?**(要 / 不要 / 让你改)
   - **给谁用?**——哪些**角色/职能**(→ `division`,如 engineering / gtm)、哪些**项目**(默认所有项目)。
   **没等到我明确回复之前,绝不写文件。**
4. 我确认 + 给了范围后,你才落盘:
   - 把草稿写到一个临时文件,例如 `/tmp/learn-<name>.md`;
   - **先定位 one-creator repo 根(F1 教训 2026-07-14:你多半在项目目录而非 repo 里;
     绝不 `find /` 全盘搜——机器上可能有陈旧 worktree/旧分叉,搜到的旧脚本没有 ack 闸、写盘还会污染陌生工作树)**:
     ```
     OC_REPO=$(python3 -c "import json,os;print(json.load(open(os.path.expanduser('~/.claude/oc/harness-version')))['repo'])")
     ```
     (没有戳文件才退回默认 `~/workspace/one-creator`;两者都无 = 停下问人,别搜。)
   - 跑:
     ```
     python3 "$OC_REPO/brain-mcp/bridge/sourcing/learn-skill.py" --name <name> --content-file /tmp/learn-<name>.md \
        --desc "<一句话>" --division <division> [--project <slug 或省略=所有>] --from session \
        --ack <name> --ack-quote "<我确认时的原话,逐字>"
     ```
   - **`--ack <name>` + `--ack-quote <原话>` 是 P6 per-item 硬闸**(缺一/传错脚本直接拒):
     ack 代表我【针对这一条】明确点了头;ack-quote 是**证据**——我的确认原话逐字转贴,且**原话必须包含
     `<name>` 本身**(脚本校验)。所以问我确认时,直接让我回复:**`确认升级 <name>`**。
     ⚠️ 我对别的事说的"确认/可以/安排吧",以及"你看着办/该升级就升级"这类**模糊委托,统统不算**本条的 YES
     ——它们不含 name,转贴必被拒;每条 skill 单独问、单独拿 ack,绝不合并搭车、绝不替我解读
     (2026-07-08 实测:一句范围外的"确认"曾把搁置的 promote 连带执行;2026-07-15 实测:"你看着办"
     曾被解读成授权而自我 ack——所以现在要证据)。
     它会写 `team/skills/<name>.md` + 在 `resources.yaml` 加一条绑定。
   - **⛔ 资源中心唯一写入口就是这个脚本。绝不直接 Edit/Write `resources.yaml` 或 `team/core/skills/`**
     ——直接改文件=绕过 ack 治理门(2026-07-16 实测:有 actor 幻觉"skill 已存在"后径直编辑
     resources.yaml 补条目)。哪怕脚本报错,也是回来问人,不是换成手改。
5. 一句话回我:**写了哪条 skill、绑给谁**,并讲清两轨生效路径(F12 澄清 2026-07-14,别再误导):
   - **CC/Codex 手(最常见)**:全加载+运行期门模型——一旦它被当前 `/do` 流程或项目 squad 纳入就即用,**无需 install、无需等物化**;
   - **脑侧 Hermes 角色**:非 tier:0 的 skill 要**bind 进 roster 该角色的 `skills:` 列表**再跑 install-team
     才会物化成 profile 文件(单跑 install-team 不会自动发,这是设计不是漏)。

## 边界(别乱塞)

- 只沉淀**会改变未来做法**的可复用流程/坑;一次性的调试、已在代码/历史里的,别记。
- 跨项目的**全局事实/用户偏好**(不属于某个项目)→ 不走这条,归全局记忆层(`MEMORY.md`/`USER.md`)。
- 不确定给谁用 / 该不该收 → **问我**,别自己拍板写真相源。
