---
description: "把这次 session 踩的坑/摸出的流程,蒸馏成一条 skill,经你确认后写进 team 资源中心(唯一真相源)"
argument-hint: "(无需参数;可选:一句话提示这次想沉淀什么)"
surfaces: [cc]
---

# /learn — 把这次 session 学到的,蒸馏成一条 skill 进资源中心

这是**人工策展**入口:由你主动触发,我(手)读这次 session + 项目记忆,蒸馏出**一条成型 skill**,
**停下来给你看 + 问你给谁用**,你点头了才写进 **team 资源中心**(`team/resources.yaml` + `team/skills/`,
唯一真相源)。写进去后跑 install-team,它就发到相关角色。

> 跟"自动学习"分工:那条是后台 hook 顺手记一句、每周 Hermes 慢慢炼(放角色 profile 当候选);
> **这条是你拍板的高质量入口,直接进真相源。**

## 做法(必须停下来等我确认)

1. **读料**:回顾**这次整个 session**——踩过的坑、摸出来的可复用流程/做法;需要时 `recall_memory` 看项目记忆补充。
   (`$ARGUMENTS` 若给了提示,就聚焦它。)
2. **蒸馏一条 skill 草稿**:写成一个成型的 `SKILL.md`(开头一段说清"何时用 + 怎么做",含踩过的坑)。
   起一个短横线小写的 `name`(如 `oc-e2e-demo-calc-conv`)。
3. **★停下来★**,把草稿摆给我看,并问我两件事:
   - **收不收?**(要 / 不要 / 让你改)
   - **给谁用?**——哪些**角色/职能**(→ `division`,如 engineering / gtm)、哪些**项目**(默认所有项目)。
   **没等到我明确回复之前,绝不写文件。**
4. 我确认 + 给了范围后,你才落盘:
   - 把草稿写到一个临时文件,例如 `/tmp/learn-<name>.md`;
   - 跑:
     ```
     python3 team/scripts/learn-skill.py --name <name> --content-file /tmp/learn-<name>.md \
        --desc "<一句话>" --division <division> [--project <slug 或省略=所有>] --from session
     ```
     它会写 `team/skills/<name>.md` + 在 `resources.yaml` 加一条绑定。
5. 一句话回我:**写了哪条 skill、绑给谁**,并提醒我 **跑 `bash team/scripts/install-team.sh`** 让它发到相关角色。

## 边界(别乱塞)

- 只沉淀**会改变未来做法**的可复用流程/坑;一次性的调试、已在代码/历史里的,别记。
- 跨项目的**全局事实/用户偏好**(不属于某个项目)→ 不走这条,归全局记忆层(`MEMORY.md`/`USER.md`)。
- 不确定给谁用 / 该不该收 → **问我**,别自己拍板写真相源。
